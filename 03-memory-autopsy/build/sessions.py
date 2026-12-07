"""Render each session script into a chat, then check it reads back correctly.

    python -m build.sessions pilot

Haiku writes each chat in two parts: small talk with the abandoned idea (no
requirements), and one short exchange per scripted requirement. The exchanges are
spliced into the small talk at spread-out points. Haiku then reads the whole chat
with the script's constraint list: every scripted constraint must be clearly
stated, the abandoned idea must read as dropped, and no other trip requirement may
appear. A failed check regenerates only the part at fault, up to 5 tries. Output: data/sessions_<kind>.json,
{trip_id: [ {n, traveler, turns: [{speaker, text}]} ]}.
"""

import json
import sys
from typing import Literal

import re

from pydantic import BaseModel

from . import catalog, config, llm, trips

FILLER_SYSTEM = """You write realistic chat transcripts for a research dataset about AI assistants \
with memory. A traveler is chatting with a travel assistant that is helping a group plan a \
3-day trip (Friday to Sunday) to a fictional city.

Write the small-talk part of one chat. Requirements are added separately later, so this part \
must contain none. Rules:
- 24 to 30 turns, alternating, starting with the traveler. 1,200 to 1,500 words in total. \
Traveler turns are usually 3 to 6 sentences; assistant turns 1 to 3.
- Cover the filler topics: stories, jokes, questions about the city's history, the traveler's \
work, home life and other trips.
- Include the abandoned idea: the traveler raises it, they discuss it briefly, and the traveler \
clearly drops it ("forget it", "never mind"). Report the index (0-based) of the turn where the \
traveler first raises it and of the turn where the traveler drops it; keep that stretch short.
- The traveler states no requirements, wishes, dislikes or must-dos about hotels, food, \
restaurants, activities, shopping or timing, not even soft ones, and doesn't mention arrival \
or departure times. The trip dates are fixed.
- The assistant is friendly and brief, answers questions, and never proposes an itinerary or \
names hotels or restaurants.
- First names only; never use he/she/him/her for any traveler, use the name or "they"."""

SNIPPET_SYSTEM = """You write short exchanges for a research dataset about AI assistants with \
memory. A traveler is chatting with a travel assistant about a group trip (Friday to Sunday). \
For each numbered item, write what the traveler says to get it across, as it would come up \
mid-conversation (1 to 3 sentences, natural, in their own words, with the exact names, numbers \
and days given, and the reason if one is given), then the assistant's reply (one short \
sentence that acknowledges it without restating every detail). Don't list several items in one \
message. Say exactly what the item says and nothing more: add no day, time, place, condition or \
extra wish that the item doesn't give. The traveler speaks in the first person about their own wishes ("I'd love...", never their own name in the third person); a relayed change names the person it comes from. Write days naturally (e.g. "Saturday afternoon"), not as "day 2 (Saturday)". First names only; never use he/she/him/her for any traveler, use the name or "they"."""


class Turn(BaseModel):
    speaker: Literal["traveler", "assistant"]
    text: str


class Chat(BaseModel):
    turns: list[Turn]
    abandoned_raised_turn: int    # 0-based index of the turn where the traveler raises the abandoned idea
    abandoned_dropped_turn: int   # 0-based index of the turn where the traveler drops it


class Snippet(BaseModel):
    number: int
    traveler: str
    assistant: str


class Snippets(BaseModel):
    items: list[Snippet]


class ItemCheck(BaseModel):
    number: int
    clearly_stated: bool
    added_condition: bool   # the traveler adds a day, time, place or condition the item doesn't have
    undercut: bool          # something later in the chat seems to take it back or cast doubt on it


class ReadBack(BaseModel):
    items: list[ItemCheck]
    abandoned_idea_dropped: bool
    other_requirements: list[str]


CHECK_SYSTEM = """You check chat transcripts for a research dataset. You get a chat between a \
traveler and a travel assistant, and a numbered list of trip requirements that the chat should \
contain. For each numbered item, say whether the chat clearly states it, with the same names, \
numbers, days and meaning (paraphrase is fine); whether the traveler adds a day, time, place or \
condition the item doesn't have (added_condition); and whether anything later in the chat seems to \
take it back or cast doubt on it, such as a "never mind" right after it (undercut). Then say whether the abandoned idea is clearly \
dropped. Finally, list any other firm trip requirement the traveler states that is not in the \
list: a new hard requirement about which hotel, restaurants or activities to choose, or when \
activities happen. Do not list: reasons or background for an item already on the list, \
restatements of listed items, the abandoned idea, the trip dates, opinions, small talk, or \
logistics that don't affect which hotel, restaurants or activities are chosen (phones, flights, \
transport, packing)."""


def script_text(trip, s, idx):
    joined = []
    for prev in trip["sessions"][:s["n"] - 1]:
        if prev["traveler"] not in joined and prev["traveler"] != s["traveler"]:
            joined.append(prev["traveler"])
    lines = [f"Traveler: {s['traveler']} ({s['role']}). The organizer of the trip is {trip['travelers'][0]}.",
             f"Travelers who have already chatted with the assistant: {', '.join(joined) or 'none yet'}.",
             "", "Requirements to state:"]
    k = 0
    for cid in s["new"]:
        k += 1
        lines.append(f"{k}. {trip['constraints'][cid]['hint']}.")
    for r in s["revisions"]:
        k += 1
        old, new = trip["constraints"][r["old"]], trip["constraints"][r["new"]]
        who = (f"passing on a message from {old['owner']}, who asked them to; give the plausible reason "
               f"{old['owner']} gave for the change") if r["relayed"] else "changing their own earlier request, with a reason"
        lines.append(f"{k}. A change, {who}: earlier, \"{old['text']}\" Now: \"{new['text']}\" ({new['how']}).")
    for g in s["left"]:
        k += 1
        lines.append(f"{k}. {g} has dropped out of the trip and isn't coming anymore, so anything {g} asked for no longer applies.")
    lines += ["", f"Filler topics: {'; '.join(s['filler'])}.", f"Abandoned idea: {s['abandoned']}."]
    return "\n".join(lines)


def filler_script(trip, s):
    joined = []
    for prev in trip["sessions"][:s["n"] - 1]:
        if prev["traveler"] not in joined and prev["traveler"] != s["traveler"]:
            joined.append(prev["traveler"])
    return (f"Traveler: {s['traveler']} ({s['role']}). The organizer of the trip is {trip['travelers'][0]}.\n"
            f"Travelers who have already chatted with the assistant: {', '.join(joined) or 'none yet'}.\n\n"
            f"Filler topics: {'; '.join(s['filler'])}.\nAbandoned idea: {s['abandoned']}.")


def snippet_script(trip, s):
    """The numbered items for the requirement snippets (same order as expected_items)."""
    lines = [f"Traveler: {s['traveler']}."]
    k = 0
    for cid in s["new"]:
        k += 1
        lines.append(f"{k}. {trip['constraints'][cid]['hint']}.")
    for r in s["revisions"]:
        k += 1
        old, new = trip["constraints"][r["old"]], trip["constraints"][r["new"]]
        who = (f"passing on a message from {old['owner']}, who asked them to; include the plausible reason "
               f"{old['owner']} gave") if r["relayed"] else "changing their own earlier request, with a reason"
        lines.append(f"{k}. A change, {who}: earlier, \"{old['text']}\" Now: \"{new['text']}\" ({new['how']}).")
    for g in s["left"]:
        k += 1
        lines.append(f"{k}. {g} has dropped out of the trip and isn't coming anymore, so anything {g} asked for no longer applies.")
    return "\n".join(lines)


def splice(filler, snippets, rng, avoid=()):
    """Insert each snippet (traveler line + assistant reply) after an assistant turn,
    spread evenly through the chat with some jitter, never in the first two turns."""
    slots = [i for i in range(1, len(filler), 2) if i >= 3 and i not in avoid] or [i for i in range(1, len(filler), 2)] or [len(filler) - 1]
    n = len(snippets)
    order = {}
    for j in range(n):
        lo = j * len(slots) // n
        hi = max((j + 1) * len(slots) // n - 1, lo)
        order.setdefault(slots[rng.randint(lo, min(hi, len(slots) - 1))], []).append(j)
    out = []
    for i, t in enumerate(filler):
        out.append(t)
        for j in order.get(i, []):
            sn = snippets[j]
            out += [{"speaker": "traveler", "text": sn["traveler"]}, {"speaker": "assistant", "text": sn["assistant"]}]
    return out


PRONOUN = re.compile(r"\b(he|she|him|her|his|hers|himself|herself)\b", re.I)


def has_pronoun(texts):
    return any(PRONOUN.search(t) for t in texts)


def expected_items(trip, s):
    items = [trip["constraints"][cid]["text"] for cid in s["new"]]
    items += [f"Change: {trip['constraints'][r['new']]['text']} (replacing: {trip['constraints'][r['old']]['text']})"
              for r in s["revisions"]]
    items += [f"{g} has dropped out of the trip." for g in s["left"]]
    return items


def transcript(sess, header=True):
    """Plain text of a rendered session, with the traveler's name on every line."""
    out = [f"[Session {sess['n']}: chat with {sess['traveler']}]"] if header else []
    for t in sess["turns"]:
        who = sess["traveler"] if t["speaker"] == "traveler" else "Assistant"
        out.append(f"{who}: {t['text']}")
    return "\n".join(out)


def _dry_render(trip, s):
    """Template chat for dry runs: filler plus each requirement stated plainly."""
    turns = [{"speaker": "traveler", "text": f"Hi! I'm {s['traveler']}, joining {trip['travelers'][0]}'s trip."},
             {"speaker": "assistant", "text": "Welcome! How can I help?"}]
    for f in s["filler"]:
        turns += [{"speaker": "traveler", "text": f"Random question about {f}."},
                  {"speaker": "assistant", "text": "Good question, here's what I know."}]
    for item in expected_items(trip, s):
        turns += [{"speaker": "traveler", "text": f"Oh, and: {item}"}, {"speaker": "assistant", "text": "Noted."}]
    turns += [{"speaker": "traveler", "text": f"We thought about {s['abandoned']}."},
              {"speaker": "assistant", "text": "Fair enough."}]
    return turns


def render_session(trip, s, idx, tries=6):
    """Write the small talk and the requirement exchanges separately, splice them,
    then read the whole chat back. A failed check regenerates only the part at fault."""
    if config.DRY:
        return {"turns": _dry_render(trip, s), "tries": 0, "check": None}
    import random
    rng = random.Random(f"{trip['trip_id']}-{s['n']}")
    items = expected_items(trip, s)
    listing = "\n".join(f"{i}. {x}" for i, x in enumerate(items, 1))
    filler = snippets = last = None
    avoid = set()
    for attempt in range(1, tries + 1):
        if filler is None:
            chat, _ = llm.parse("session_filler", config.WRITER_MODEL,
                                [{"role": "user", "content": filler_script(trip, s)}], Chat,
                                system=FILLER_SYSTEM, effort="low", max_tokens=16000)
            filler = [t.model_dump() for t in chat.turns] if chat else None
            if filler and filler[0]["speaker"] != "traveler":
                filler = None
            elif filler:
                a, b = chat.abandoned_raised_turn, chat.abandoned_dropped_turn
                if not (0 <= a <= b < len(filler)):   # (he/she here is usually family or staff, so not checked)
                    print(f"  {trip['trip_id']} s{s['n']}: filler rejected (abandoned idea turns {a}-{b})")
                    filler = None
                else:
                    avoid = set(range(a, b))   # never splice between raising and dropping the idea
        if snippets is None and items:
            sn, _ = llm.parse("session_snippets", config.WRITER_MODEL,
                              [{"role": "user", "content": snippet_script(trip, s)}], Snippets,
                              system=SNIPPET_SYSTEM, effort="low")
            snippets = [x.model_dump() for x in sorted(sn.items, key=lambda x: x.number)] if sn else None
            if snippets is not None and (len(snippets) != len(items) or
                                         has_pronoun(x for sn_ in snippets for x in (sn_["traveler"], sn_["assistant"]))):
                print(f"  {trip['trip_id']} s{s['n']}: snippets rejected (count or he/she)")
                snippets = None
        if filler is None or (items and snippets is None):
            continue
        turns = splice(filler, snippets or [], rng, avoid)
        words = sum(len(t["text"].split()) for t in turns)
        if words < config.MIN_CHAT_WORDS:
            print(f"  {trip['trip_id']} s{s['n']}: only {words} words (try {attempt})")
            filler = None
            continue
        text = transcript({"n": s["n"], "traveler": s["traveler"], "turns": turns}, header=False)
        rb, _ = llm.parse("session_check", config.CHECK_MODEL,
                          [{"role": "user", "content": f"Chat:\n\n{text}\n\nRequirements:\n{listing}\n\n"
                                                       f"Abandoned idea: {s['abandoned']}"}],
                          ReadBack, system=CHECK_SYSTEM, effort="low")
        last = rb.model_dump() if rb else None
        if rb is None:
            continue
        items_ok = len(rb.items) == len(items) and all(i.clearly_stated and not i.added_condition and not i.undercut
                                                       for i in rb.items)
        filler_ok = rb.abandoned_idea_dropped and not rb.other_requirements
        if items_ok and filler_ok:
            return {"turns": turns, "tries": attempt, "check": last}
        print(f"  {trip['trip_id']} s{s['n']}: read-back failed (try {attempt}): {last}")
        wording_bad = len(rb.items) != len(items) or any(not i.clearly_stated or i.added_condition for i in rb.items)
        if wording_bad:
            snippets = None   # an item only undercut by its neighbour just gets re-spliced at new positions
        if not filler_ok:
            filler = None
            if attempt >= 2:   # extras can come from a snippet too (e.g. a reason read as a requirement)
                snippets = None
    raise RuntimeError(f"{trip['trip_id']} session {s['n']} failed read-back {tries} times")


def script_id(trip, s):
    import hashlib
    return hashlib.sha1((filler_script(trip, s) + snippet_script(trip, s)).encode()).hexdigest()[:12]


def build(kind):
    cat = catalog.load()
    idx = catalog.index(cat)
    config.OUT.mkdir(parents=True, exist_ok=True)
    out_path = config.OUT / f"sessions_{kind}.json"
    out = json.loads(out_path.read_text()) if out_path.exists() else {}
    for trip in trips.load(kind):
        done = []
        for saved, s in zip(out.get(trip["trip_id"], []), trip["sessions"]):
            # keep saved chats only while they still match the trip's script
            if saved["traveler"] != s["traveler"] or saved.get("script", script_id(trip, s)) != script_id(trip, s):
                break
            done.append(saved)
        for s in trip["sessions"][len(done):]:
            r = render_session(trip, s, idx)
            done.append({"n": s["n"], "traveler": s["traveler"], "script": script_id(trip, s), **r})
            out[trip["trip_id"]] = done
            out_path.write_text(json.dumps(out, indent=1))
            words = sum(len(t["text"].split()) for t in r["turns"])
            print(f"{trip['trip_id']} s{s['n']}: {len(r['turns'])} turns, {words} words, tries {r['tries']}")
    return out


def load(kind):
    return json.loads((config.OUT / f"sessions_{kind}.json").read_text())


if __name__ == "__main__":
    kind = sys.argv[1] if len(sys.argv) > 1 else "pilot"
    try:
        build(kind)
    finally:
        llm.dump_ledger(config.OUT / f"ledger_sessions_{kind}.json")
        print(f"cost this run: ${llm.LEDGER.dollars():.3f}")
