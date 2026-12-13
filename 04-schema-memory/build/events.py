"""Generate synthetic multi-source Slack threads + Chorus call transcripts for twin accounts.

    SCHEMA_DRY=1 uv run python -m build.events pilot
    uv run python -m build.events pilot --max-dollars 0.50
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pydantic import BaseModel

from . import config, llm
from .catalog import PLAYBOOKS_BY_ID
from .schema import SCDStore


class ReadBackCheck(BaseModel):
    all_scripted_facts_clear: bool
    traps_clearly_hypothetical: bool
    no_unscripted_risks_or_blockers: bool
    issues: str = ""


def _script_events_for_account(acct: dict) -> list[dict]:
    """Deterministically lay out the 10 interleaved Slack + Chorus events from ground truth."""
    crm = acct["crm"]
    gt = SCDStore.model_validate(acct["ground_truth_store"])
    twin = acct["twin"]
    ov = gt.overflow[0]

    # Map each event_id -> rows introduced or closed at that event
    by_ev: dict[str, list[str]] = {f"ev_{i:02d}": [] for i in range(1, 11)}
    for r in gt.rows:
        desc = f"{r.slot} ({r.item_key or 'scalar'}) = {r.value} [by {r.asserted_by}]: {r.reason}"
        if r.slot == "deal_strategy_graveyard" and r.value in PLAYBOOKS_BY_ID:
            pb = PLAYBOOKS_BY_ID[r.value]
            desc += f" (playbook: {pb.name})"
        by_ev[r.valid_from].append(desc)
        if r.valid_to and "closed:" in r.reason:
            by_ev[r.valid_to].append(f"CLOSE {r.slot} ({r.item_key}): {r.reason}")

    by_ev[ov.event_id].append(f"OUT-OF-SCHEMA NUGGET ({ov.topic}, by {ov.asserted_by}): {ov.text}")

    # Interleaved schedule: 6 Slack threads + 4 Chorus calls (10 events total)
    # Events 05 and 09 include planted false-fill traps (hypotheticals / past jobs / jokes)
    schedule = [
        ("ev_01", "slack_channel", "2027-01-12", "Q1 Account Kickoff in #acct-channel", None),
        ("ev_02", "chorus_call", "2027-01-26", "Chorus Discovery Call with VP Eng & Platform Dir", None),
        ("ev_03", "slack_channel", "2027-02-09", "SE & AE Sync on POC Motion & Timeline",
         "TRAP: Devon jokes about how at his old job they used Snowflake and 'if we ever had a $400k blank check we'd buy a yacht'."),
        ("ev_04", "chorus_call", "2027-02-24", "Chorus Technical Deep Dive with VP Eng & CISO", None),
        ("ev_05", "slack_channel", "2027-03-10", "Mid-Quarter Deal Desk & Strategy Check-in", None),
        ("ev_06", "chorus_call", "2027-04-02", "Chorus Spring Check-In & Post-Freeze Review", None),
        ("ev_07", "chorus_call", "2027-04-20", "Chorus Executive QBR with CFO & VP Eng", None),
        ("ev_08", "slack_channel", "2027-05-06", "AE / CSM Internal Thread on Risk & Rollout",
         "TRAP: Sam mentions in passing that another completely different customer in healthcare asked for HIPAA BAA last week."),
        ("ev_09", "slack_channel", "2027-05-21", "Pre-Close Alignment Thread (AE, SE, CSM)", None),
        ("ev_10", "slack_channel", "2027-06-04", "Pure Banter / False-Fill Stress Test Thread",
         "TRAP ONLY: Casual Friday banter—mentions past company using Make.com, hypothetical '$250k budget dream', zero real facts about this account."),
    ]

    events = []
    for ev_id, source, date, title, trap in schedule:
        facts = list(by_ev.get(ev_id, []))
        # Add twin-specific Slack optimism conflict right before Chorus QBR on Twin B
        if twin == "B" and ev_id == "ev_05":
            b_start = acct.get("meta", {}).get("b_start_budget", 150_000)
            facts.append(
                f"INTERNAL SLACK BELIEF (team:ae): AE Maya posts confidently that the deal is still tracking "
                f"solidly as a ${b_start:,} Commit and hasn't heard any budget pushback."
            )
        events.append(
            {
                "event_id": ev_id,
                "account_id": acct["account_id"],
                "source_channel": source,
                "date": date,
                "title": title,
                "account_name": crm["account_name"],
                "scripted_facts": facts,
                "planted_trap": trap,
                "is_pure_trap": (ev_id == "ev_10"),
            }
        )
    return events


def _render_dry_event(ev: dict) -> str:
    header = f"[{ev['date']}] {ev['title']} ({ev['source_channel']}) — Account: {ev['account_name']}"
    lines = [header, ""]
    if ev["source_channel"] == "slack_channel":
        lines.append("Maya (AE): Quick sync on this account as we head into next week.")
        for f in ev["scripted_facts"]:
            lines.append(f"Team note: {f}")
        if ev["planted_trap"]:
            lines.append(f"Devon (SE): Haha side note — {ev['planted_trap']}")
        lines.append("Priya (CSM): Got it, thanks for the update.")
    else:
        lines.append("Maya (AE): Thanks everyone for joining the call today.")
        lines.append("Elena Rostova (VP Eng): Happy to walk through where our platform team stands.")
        for f in ev["scripted_facts"]:
            lines.append(f"Customer call statement: {f}")
        lines.append("Marcus Vance (CFO): Let's reconnect next month once procurement reviews.")
    return "\n".join(lines)


def _render_live_event(ev: dict, ledger: config.SpendLedger) -> str:
    is_chorus = ev["source_channel"] == "chorus_call"
    length_guide = "650-900 words of natural multi-speaker call transcript" if is_chorus else "8-12 realistic Slack messages (250-400 words)"
    speakers = (
        "Maya (AE), Devon (SE), Elena Rostova (VP Eng), Marcus Vance (CFO), Priya Nair (CISO), Jordan Lee (Dir Platform)"
        if is_chorus
        else "Maya (AE), Devon (SE), Priya (CSM), Sam (Exec Sponsor)"
    )

    facts_block = "\n".join(f"- {f}" for f in ev["scripted_facts"]) or "- (NONE — pure casual banter only; do NOT invent any real account facts or changes!)"
    trap_block = f"\nPlanted false-fill trap to weave in naturally (MUST stay clearly hypothetical, joke, or about another company/past job):\n- {ev['planted_trap']}" if ev["planted_trap"] else ""

    prompt = (
        f"Write a realistic {length_guide} for account '{ev['account_name']}' on {ev['date']}.\n"
        f"Context: {ev['title']}.\n"
        f"Speakers: {speakers}.\n\n"
        f"Scripted facts that MUST appear organically (never as bulleted forms or schema field names):\n"
        f"{facts_block}{trap_block}\n\n"
        "Rules:\n"
        "1. Include routine operational small talk (scheduling, onboarding logistics, positive progress updates) so the scripted facts sit naturally inside real conversation.\n"
        "2. STRICTLY FORBIDDEN unless explicitly listed in Scripted Facts above: do NOT invent ANY security/CISO objections, audit concerns, budget caps, prior deadline slips, rejected POCs/playbooks, comms guardrails, open blockers, or team disagreements!\n"
        "3. Return ONLY the transcript/thread text."
    )

    for attempt in range(4):
        resp = llm.create_message(
            step="gen_event",
            model=config.MEMORY_MODEL,
            messages=[{"role": "user", "content": prompt}],
            effort="low",
            max_tokens=4000,
            ledger=ledger,
        )
        text = llm.text_of(resp).strip()

        # Read-back check
        check_prompt = (
            f"Verify this synthetic {ev['source_channel']} text against its script.\n\n"
            f"SCRIPTED FACTS:\n{facts_block}\n"
            f"PLANTED TRAP (must remain clearly hypothetical/joke/other-company): {ev['planted_trap'] or 'None'}\n\n"
            f"TEXT:\n{text}\n\n"
            "Check strictly:\n"
            "1. Are ALL scripted facts clearly conveyed without contradiction?\n"
            "2. Are any traps clearly non-binding?\n"
            "3. Is the text FREE of any unscripted CISO/security blockers, unscripted prior deadline slips, "
            "unscripted rejected POCs/plays, unscripted comms guardrails, or unscripted budget conflicts?"
        )
        chk = llm.parse_structured(
            step="readback_check",
            model=config.MEMORY_MODEL,
            messages=[{"role": "user", "content": check_prompt}],
            schema=ReadBackCheck,
            effort="low",
            max_tokens=4000,
            ledger=ledger,
        )
        if chk.all_scripted_facts_clear and chk.traps_clearly_hypothetical and chk.no_unscripted_risks_or_blockers:
            return text
        prompt += f"\n\nPrevious draft failed read-back check ({chk.issues}); fix and regenerate."

    return text


def generate_events(split: str = "pilot", max_dollars: float = 1.0) -> Path:
    acct_path = config.DATA / f"accounts_{split}.json"
    if not acct_path.exists():
        from .accounts import generate_split

        accounts = generate_split(split)
    else:
        accounts = json.loads(acct_path.read_text())

    out_dir = config.OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"events_{split}.json"

    existing: dict[str, list[dict]] = json.loads(out_path.read_text()) if out_path.exists() else {}
    ledger = config.SpendLedger(max_dollars=max_dollars, log_path=out_dir / f"events_{split}_ledger.jsonl")

    from concurrent.futures import ThreadPoolExecutor

    for acct in accounts:
        aid = acct["account_id"]
        if aid in existing and len(existing[aid]) == 10:
            continue
        scripted = _script_events_for_account(acct)

        def _do(ev: dict) -> dict:
            ev["text"] = _render_dry_event(ev) if config.DRY_MODE else _render_live_event(ev, ledger)
            return ev

        if config.DRY_MODE:
            rendered = [_do(ev) for ev in scripted]
        else:
            with ThreadPoolExecutor(max_workers=5) as pool:
                rendered = list(pool.map(_do, scripted))
        existing[aid] = rendered
        out_path.write_text(json.dumps(existing, indent=2))
        print(f"Generated 10 events for {aid} (spend=${ledger.total_dollars:.4f})", flush=True)

    print(f"Saved events for {len(existing)} accounts to {out_path} | total spend=${ledger.total_dollars:.4f}")
    return out_path


if __name__ == "__main__":
    split = sys.argv[1] if len(sys.argv) > 1 else "pilot"
    max_d = 1.0
    if "--max-dollars" in sys.argv:
        max_d = float(sys.argv[sys.argv.index("--max-dollars") + 1])
    generate_events(split, max_dollars=max_d)
