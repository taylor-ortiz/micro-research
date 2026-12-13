"""Sonnet-writer ablation on the exact 120 frozen Main Study events.

Tests whether upgrading ONLY the SCD Type 2 writer (Haiku 5.5 -> Sonnet 5.5,
plus tight write-hygiene rules learned from Haiku's logs) closes the gap to `oracle` (92%)
and fixes the deterministic $0 cross-account conflict rollup and Blind Pairwise Critic.

    SCHEMA_DRY=1 uv run python -m build.sonnet_writer_ablation
    uv run python -m build.sonnet_writer_ablation --max-dollars 6.5
"""

from __future__ import annotations

import argparse
import json
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config, llm
from .critic_and_rollup import _f1, run_blind_pairwise_critic
from .probes import CHAINED_IDS, SINGULAR_IDS, run_and_grade_probes
from .router import route_write_event
from .schema import OVERFLOW_GATE_PROMPT, SCHEMA_V1, SLOTS_BY_NAME, OverflowNote, SCDStore
from .systems import OverflowDraft, SchemaMemorySystem, SlotWritePlan


class CleanSonnetSchemaSystem(SchemaMemorySystem):
    """SchemaMemorySystem with Sonnet 5.5 writing + disciplined write-hygiene rules."""

    def _write_slots(self, event: dict, active_slots: list[str]) -> SlotWritePlan:
        if not active_slots:
            return SlotWritePlan(operations=[])
        if config.DRY_MODE:
            return self._dry_extract_ops(event, active_slots)

        slot_blocks = []
        for sname in active_slots:
            spec = SLOTS_BY_NAME[sname]
            cur_rows = self.store.current_rows(sname)
            cur_txt = (
                "; ".join(
                    f"[{r.item_key or 'scalar'}]={r.value} ({r.status}, {r.source_channel}/{r.asserted_by})"
                    for r in cur_rows
                )
                or "(currently empty / null)"
            )
            slot_blocks.append(f"- {spec.name} ({spec.shape}): {spec.description}\n  Current state: {cur_txt}")

        prompt = (
            "You maintain a clean, high-precision SCD Type 2 account memory store from Slack threads and Chorus calls.\n"
            "Extract ONLY concrete, durable updates for the candidate slots below.\n"
            "STRICT WRITE-HYGIENE RULES:\n"
            "1. Ignore jokes, hypotheticals ('what if...'), past-job anecdotes, or other customers.\n"
            "2. Put ONLY the concise current state in `value` (e.g., '$50,000 cap', '2027-06-30', 'open', 'resolved', "
            "'neutral', 'act_and_report', 'pb_05 Guided Pilot') and put the explanation/backstory in `reason`.\n"
            "3. Reuse the EXACT same `item_key` when updating an existing set item (e.g., an objection moving open -> resolved -> open, or active_play pivoting).\n"
            "4. `real_timeline_and_slippage`: ONLY update for the actual deal close / production go-live target date. "
            "NEVER overwrite it with a minor meeting, architecture review, or workshop date!\n"
            "5. `status='cross_source_conflict'`: Use ONLY when one channel genuinely CONTRADICTS another "
            "(e.g., CFO freezing spend below an AE's Slack Commit forecast, or CISO blocking a team's proposed play). "
            "NEVER tag normal friendly progression or budget expansion ($20k -> $35k -> $50k) as a conflict!\n"
            "6. `open_commitments_and_blockers`: ONLY record major customer-facing deliverables or real deal blockers. "
            "SKIP ephemeral micro-tasks like sending calendar invites, weekly recap emails, or routine scheduling chores.\n"
            "7. If a temporary condition lifts/ends, emit action='RETRACT' with its matching `item_key`.\n"
            "8. Omit slots with no genuine change.\n\n"
            f"EVENT METADATA: id={event['event_id']} | date={event['date']} | source={event['source_channel']}\n\n"
            f"CANDIDATE SLOTS:\n" + "\n".join(slot_blocks) + "\n\n"
            f"CONVERSATION:\n{event['text']}"
        )
        return llm.parse_structured(
            step="write_sonnet_schema",
            model=config.ANSWER_MODEL,  # Sonnet 5.5 writer!
            messages=[{"role": "user", "content": prompt}],
            schema=SlotWritePlan,
            effort="low",
            max_tokens=8000,
            ledger=self.ledger,
        )

    def _write_overflow(self, event: dict) -> OverflowNote | None:
        if config.DRY_MODE:
            return super()._write_overflow(event)
        prompt = (
            f"{OVERFLOW_GATE_PROMPT}\n\n"
            f"EVENT ({event['source_channel']} @ {event['date']}):\n{event['text']}\n\n"
            "If there is a genuine durable out-of-schema account nugget (not a joke or hypothetical), "
            "set should_save=true and summarize it in one crisp sentence."
        )
        draft = llm.parse_structured(
            step="overflow_sonnet_schema",
            model=config.ANSWER_MODEL,
            messages=[{"role": "user", "content": prompt}],
            schema=OverflowDraft,
            effort="low",
            max_tokens=4000,
            ledger=self.ledger,
        )
        if not draft.should_save or not draft.text.strip():
            return None
        return OverflowNote(
            note_id=f"ov_{len(self.store.overflow) + 1:03d}_{event['event_id']}",
            account_id=self.account_id,
            topic=draft.topic or "general",
            text=draft.text.strip(),
            source_channel=event["source_channel"],
            asserted_by=draft.asserted_by,
            event_id=event["event_id"],
        )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-dollars", type=float, default=6.5)
    args = ap.parse_args()

    accounts = json.loads((config.DATA / "accounts_main.json").read_text())
    ev_src = (config.OUT / "events_main.json") if config.DRY_MODE else (config.DATA / "events_main.json")
    events_by_acct = json.loads(ev_src.read_text())

    out_dir = (config.OUT / "runs" / "main_sonnet_writer")
    out_dir.mkdir(parents=True, exist_ok=True)
    snap_dir = out_dir / "snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    results_path = out_dir / "results.jsonl"
    ledger = config.SpendLedger(max_dollars=args.max_dollars, log_path=out_dir / "ledger.jsonl")

    existing: list[dict] = (
        [json.loads(l) for l in results_path.read_text().splitlines() if l.strip()]
        if results_path.exists()
        else []
    )
    done_keys = {(r["account_id"], r["setup"]) for r in existing}
    io_lock = threading.Lock()

    def _run_account(acct: dict) -> None:
        aid = acct["account_id"]
        snap_path = snap_dir / f"{aid}__schema_t2_jev.json"

        # 1. Single Sonnet write pass (resumable from snapshot!)
        t2_sys = CleanSonnetSchemaSystem(aid, name="schema_t2_jev", mode="t2_jev", ledger=ledger)
        if snap_path.exists():
            sd = json.loads(snap_path.read_text())
            t2_sys.store = SCDStore.model_validate(sd["store"])
            t2_sys.write_log = sd.get("write_log", [])
        else:
            for ev in events_by_acct[aid]:
                t2_sys.ingest_event(ev)
            snap_path.write_text(json.dumps(t2_sys.snapshot(), indent=2))

        # 2. Evaluate schema_t2_jev and schema_t1 off the EXACT SAME Sonnet-written store!
        for setup_name, mode in [("schema_t2_jev", "t2_jev"), ("schema_t1", "t1")]:
            with io_lock:
                if (aid, setup_name) in done_keys:
                    continue
            sys_obj = CleanSonnetSchemaSystem(aid, name=setup_name, mode=mode, ledger=ledger)
            sys_obj.store = SCDStore.model_validate(t2_sys.store.model_dump())
            sys_obj.write_log = list(t2_sys.write_log)

            probe_res = run_and_grade_probes(
                account=acct, system_obj=sys_obj, answer_model=config.ANSWER_MODEL, ledger=ledger
            )
            rec = {
                "pair_id": acct["pair_id"],
                "twin": acct["twin"],
                "account_id": aid,
                "setup": setup_name,
                "writer_model": config.ANSWER_MODEL,
                "answer_model": config.ANSWER_MODEL,
                "write_log": sys_obj.write_log,
                "probes": probe_res,
            }
            with io_lock:
                with results_path.open("a") as f:
                    f.write(json.dumps(rec) + "\n")
                existing.append(rec)
                done_keys.add((aid, setup_name))
                ch_ok = sum(p["passed"] for p in probe_res if p["probe_id"] in CHAINED_IDS)
                sg_ok = sum(p["passed"] for p in probe_res if p["probe_id"] in SINGULAR_IDS)
                print(
                    f"  {aid} | {setup_name:14s} (Sonnet writer) | chained={ch_ok}/8 singular={sg_ok}/4 | rows={len(sys_obj.store.rows):2d} | spend=${ledger.total_dollars:.4f}",
                    flush=True,
                )

    if config.DRY_MODE:
        for acct in accounts:
            _run_account(acct)
    else:
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(_run_account, accounts))

    # 3. Blind Pairwise Critic (Sonnet-written Type 2 vs Type 1)
    accounts_by_id = {a["account_id"]: a for a in accounts}
    pairwise = run_blind_pairwise_critic(existing, accounts_by_id, ledger, out_dir / "pairwise_critic.json")

    # 4. $0 Deterministic Cross-Account Portfolio Rollup on Sonnet-written stores!
    truth_b = {aid for aid, a in accounts_by_id.items() if a["twin"] == "B"}
    conf, slip = set(), set()
    total_rows = 0
    for aid in sorted(accounts_by_id):
        st = SCDStore.model_validate(json.loads((snap_dir / f"{aid}__schema_t2_jev.json").read_text())["store"])
        total_rows += len(st.rows)
        if any(r.status == "cross_source_conflict" for r in st.history("commercial_and_budget_posture")):
            conf.add(aid)
        if len(st.history("real_timeline_and_slippage")) >= 3:
            slip.add(aid)

    rollup = {
        "avg_rows_per_account": round(total_rows / len(accounts_by_id), 1),
        "budget_conflict": {"pred": sorted(conf), "prf": _f1(conf, truth_b)},
        "chronic_slippage": {"pred": sorted(slip), "prf": _f1(slip, truth_b)},
    }
    (out_dir / "rollup.json").write_text(json.dumps(rollup, indent=2))

    # 5. Summary report
    by_s = defaultdict(list)
    for r in existing:
        by_s[r["setup"]].append(r)

    lines = [
        "# Sonnet-Writer Ablation Summary (120 Frozen Main Events)",
        "",
        "| Setup (Sonnet Writer) | Overall | Chained (8/acct) | Chained Twin-Sep | Singular (4/acct) | Stale Leak | Trap False-Fills | Avg Mem Toks |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in ["schema_t2_jev", "schema_t1"]:
        rows = by_s[s]
        all_p = [p for r in rows for p in r["probes"]]
        ch_p = [p for p in all_p if p["probe_id"] in CHAINED_IDS]
        sg_p = [p for p in all_p if p["probe_id"] in SINGULAR_IDS]
        stale_p = [p for p in all_p if p["probe_id"] in {"s1_current_budget", "s2_expired_freeze"}]
        pairs = defaultdict(list)
        for r in rows:
            for p in r["probes"]:
                if p["probe_id"] in CHAINED_IDS:
                    pairs[(r["pair_id"], p["probe_id"])].append(bool(p["passed"]))
        tsep = [all(v) for v in pairs.values() if len(v) == 2]
        traps = [w for r in rows for w in r.get("write_log", []) if w.get("is_pure_trap")]
        ff_n = sum((w.get("ops_applied", 0) > 0 or w.get("overflow_saved", False)) for w in traps)
        avg_toks = sum(p["memory_tokens"] for p in all_p) / max(1, len(all_p))
        lines.append(
            f"| {s}_sonnet | {sum(p['passed'] for p in all_p)/max(1,len(all_p)):.0%} "
            f"| {sum(p['passed'] for p in ch_p)}/{len(ch_p)} ({sum(p['passed'] for p in ch_p)/max(1,len(ch_p)):.0%}) "
            f"| {sum(tsep)}/{len(tsep)} ({sum(tsep)/max(1,len(tsep)):.0%}) "
            f"| {sum(p['passed'] for p in sg_p)}/{len(sg_p)} ({sum(p['passed'] for p in sg_p)/max(1,len(sg_p)):.0%}) "
            f"| {sum(p.get('stale_leak', False) for p in stale_p)/max(1,len(stale_p)):.0%} "
            f"| {ff_n}/{len(traps)} | {avg_toks:.0f} |"
        )

    lines.extend(["", "## Per-Pattern Breakdown (Chained)", ""])
    pids = sorted(CHAINED_IDS)
    lines.append("| Setup | " + " | ".join(p.split("_", 1)[0] + "_" + p.split("_", 1)[1][:6] for p in pids) + " |")
    lines.append("|---|" + "---:|" * len(pids))
    for s in ["schema_t2_jev", "schema_t1"]:
        vals = []
        for pid in pids:
            ps = [p["passed"] for r in by_s[s] for p in r["probes"] if p["probe_id"] == pid]
            vals.append(f"{sum(ps)/max(1,len(ps)):.0%}")
        lines.append(f"| {s}_sonnet | " + " | ".join(vals) + " |")

    ps = pairwise["summary"]
    lines.extend([
        "",
        "## Blind Pairwise Critic (`schema_t2_jev_sonnet` vs `schema_t1_sonnet`)",
        f"- **Chained** (n={ps['chained']['n']}): Type 2 wins **{ps['chained']['t2_wins']}**, Type 1 wins **{ps['chained']['t1_wins']}**, Ties **{ps['chained']['ties']}**",
        f"- **Singular** (n={ps['singular']['n']}): Type 2 wins **{ps['singular']['t2_wins']}**, Type 1 wins **{ps['singular']['t1_wins']}**, Ties **{ps['singular']['ties']}**",
        "",
        "## $0 Deterministic Cross-Account Portfolio Rollup (Sonnet Writer)",
        f"- Avg rows per account: **{rollup['avg_rows_per_account']}**",
        f"- Budget Conflict (P/R/F1): **{rollup['budget_conflict']['prf']}** -> {rollup['budget_conflict']['pred']}",
        f"- Chronic Slippage (P/R/F1): **{rollup['chronic_slippage']['prf']}** -> {rollup['chronic_slippage']['pred']}",
    ])
    md = "\n".join(lines) + "\n"
    (out_dir / "summary.md").write_text(md)
    print("\n" + md)
    print(f"Total calls: {ledger.total_calls} | Total spend: ${ledger.total_dollars:.4f}")


if __name__ == "__main__":
    main()
