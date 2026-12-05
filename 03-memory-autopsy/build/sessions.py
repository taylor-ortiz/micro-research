"""Render each session script into a chat, then check it reads back correctly.

    python -m build.sessions pilot

Sonnet writes the chat from the script. Haiku then reads the chat with the
script's constraint list: every scripted constraint must be clearly stated, the
abandoned idea must read as dropped, and no other trip requirement may appear.
A session that fails is regenerated, up to 3 tries. Output: data/sessions_<kind>.json,
{trip_id: [ {n, traveler, turns: [{speaker, text}]} ]}.
"""

import json
import sys
from typing import Literal

from pydantic import BaseModel

from . import catalog, config, llm, trips

WRITER_SYSTEM = """You write realistic chat transcripts for a research dataset about AI assistants \
with memory. A traveler is chatting with a travel assistant that is helping a group plan a \
3-day trip (Friday to Sunday) to a fictional city. Several travelers each talk to the same \
assistant in separate chats.

Write one chat from the script you are given. Rules:
- 28 to 36 turns, alternating, starting with the traveler. 1,800 to 2,200 words in total: \
this length matters. Traveler turns are usually 3 to 6 sentences; assistant turns 1 to 3.
- Reach the length with the filler topics and small talk: stories, jokes, questions about the \
city's history, the traveler's work, home life and other trips. Never reach it by adding \
preferences about the trip.
- Most of the chat is ordinary conversation: the filler topics, small talk, questions about the \
city, and the abandoned idea (raise it, discuss it briefly, then clearly drop it).
- The traveler states each requirement in the script once, in passing, in their own words, spread \
across the chat. Don't make them a list. Use the exact names and numbers given.
- A change to an earlier requirement must be clear about what changed.
- The traveler states no other firm requirements, wishes, dislikes or must-dos beyond the script, \
about hotels, food, restaurants, activities, shopping or timing, not even soft ones ("I'd love a \
quiet dinner"). A short reason for a scripted requirement is fine. Opinions \
and logistics that don't affect the plan (phones, packing) are fine but must not sound \
like requirements. Don't mention arrival or departure times or anything else that would limit \
when the traveler is available. The trip dates are fixed (Friday to Sunday); don't discuss changing them.
- Don't use gendered pronouns for travelers; use names.
- The assistant is friendly and brief. It answers questions and acknowledges requests in a few \
words, but never summarizes the requirements, never proposes an itinerary, and never names \
specific hotels or restaurants that aren't in the script.
- Use first names only."""


class Turn(BaseModel):
    speaker: Literal["traveler", "assistant"]
    text: str


class Chat(BaseModel):
    turns: list[Turn]


class ItemCheck(BaseModel):
    number: int
    clearly_stated: bool


class ReadBack(BaseModel):
    items: list[ItemCheck]
    abandoned_idea_dropped: bool
    other_requirements: list[str]


CHECK_SYSTEM = """You check chat transcripts for a research dataset. You get a chat between a \
traveler and a travel assistant, and a numbered list of trip requirements that the chat should \
contain. For each numbered item, say whether the chat clearly states it, with the same names, \
numbers, days and meaning (paraphrase is fine). Then say whether the abandoned idea is clearly \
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


def render_session(trip, s, idx, tries=5):
    if config.DRY:
        return {"turns": _dry_render(trip, s), "tries": 0, "check": None}
    script = script_text(trip, s, idx)
    items = expected_items(trip, s)
    last = None
    for attempt in range(1, tries + 1):
        chat, _ = llm.parse("session_write", config.WRITER_MODEL,
                            [{"role": "user", "content": f"Script:\n\n{script}"}], Chat,
                            system=WRITER_SYSTEM, effort="low", max_tokens=16000)
        if chat is None:
            continue
        turns = [t.model_dump() for t in chat.turns]
        words = sum(len(t["text"].split()) for t in turns)
        if words < config.MIN_CHAT_WORDS:
            print(f"  {trip['trip_id']} s{s['n']}: only {words} words (try {attempt})")
            continue
        text = transcript({"n": s["n"], "traveler": s["traveler"], "turns": turns}, header=False)
        listing = "\n".join(f"{i}. {x}" for i, x in enumerate(items, 1))
        rb, _ = llm.parse("session_check", config.CHECK_MODEL,
                          [{"role": "user", "content": f"Chat:\n\n{text}\n\nRequirements:\n{listing}\n\n"
                                                       f"Abandoned idea: {s['abandoned']}"}],
                          ReadBack, system=CHECK_SYSTEM, effort="low")
        last = rb.model_dump() if rb else None
        ok = (rb is not None and len(rb.items) == len(items) and all(i.clearly_stated for i in rb.items)
              and rb.abandoned_idea_dropped and not rb.other_requirements)
        if ok:
            return {"turns": turns, "tries": attempt, "check": last}
        print(f"  {trip['trip_id']} s{s['n']}: read-back failed (try {attempt}): {last}")
    raise RuntimeError(f"{trip['trip_id']} session {s['n']} failed read-back {tries} times")


def build(kind):
    cat = catalog.load()
    idx = catalog.index(cat)
    config.OUT.mkdir(parents=True, exist_ok=True)
    out_path = config.OUT / f"sessions_{kind}.json"
    out = json.loads(out_path.read_text()) if out_path.exists() else {}
    for trip in trips.load(kind):
        done = out.get(trip["trip_id"], [])
        for s in trip["sessions"][len(done):]:
            r = render_session(trip, s, idx)
            done.append({"n": s["n"], "traveler": s["traveler"], **r})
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
