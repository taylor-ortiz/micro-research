"""Resumable Main Study runner, shared-write controller, blind critic, and summary reporter.

Examples:
    SCHEMA_DRY=1 uv run python -m build.run main
    uv run python -m build.run main --estimate
    uv run python -m build.run main --max-dollars 12.0
"""

from __future__ import annotations

import argparse
import json
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config
from .critic_and_rollup import run_blind_pairwise_critic, run_portfolio_rollup
from .events import generate_events
from .probes import CHAINED_IDS, SINGULAR_IDS, run_and_grade_probes
from .schema import SCDStore
from .systems import ALL_SETUP_NAMES, make_system


def estimate_run(n_accounts: int, setups: list[str]) -> float:
    total = 0.0
    for s in setups:
        # Write costs (schema_t1 & schema_t2_raw reuse schema_t2_jev's exact write store = $0!)
        if s == "schema_t2_jev":
            total += n_accounts * 10 * config.estimate_cost(config.JEV_MODEL, 1200)
            total += n_accounts * 7 * config.estimate_cost(config.MEMORY_MODEL, 1800, 400)
        elif s == "loose_notes":
            total += n_accounts * 10 * config.estimate_cost(config.MEMORY_MODEL, 1500, 350)
            total += n_accounts * 45 * config.estimate_cost(config.MEMORY_MODEL, 600, 150)
        elif s == "loose_doc":
            total += n_accounts * 10 * config.estimate_cost(config.MEMORY_MODEL, 2800, 900)

        # Read routing (Jev)
        if s == "schema_t2_jev":
            total += n_accounts * 12 * config.estimate_cost(config.JEV_MODEL, 700)

        # Answering 12 probes on Sonnet + 3 rubric critic calls
        in_toks = 11_000 if s == "long_context" else 1_700
        total += n_accounts * 12 * config.estimate_cost(config.ANSWER_MODEL, in_toks, 280)
        total += n_accounts * 3 * config.estimate_cost(config.CRITIC_MODEL, 800, 120)

    # Blind pairwise critic + portfolio rollup
    total += n_accounts * 8 * config.estimate_cost(config.CRITIC_MODEL, 1800, 120)
    total += 4 * config.estimate_cost(config.ANSWER_MODEL, 15_000, 250)
    return total


def summarize(records: list[dict], out_path: Path, pairwise: dict | None = None, rollup: dict | None = None) -> str:
    by_setup: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_setup[r["setup"]].append(r)

    lines = [
        "# Study 04 Main Run Summary (Trailing Breadcrumbs vs. Singular Facts)",
        "",
        "| Setup | Overall | Chained (8/acct) | Chained Twin-Sep | Singular (4/acct) | Stale Leak | Trap False-Fills | Avg Mem Toks |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    order = [s for s in ["oracle", "long_context", "schema_t2_jev", "loose_notes", "schema_t1", "loose_doc", "schema_t2_raw"] if s in by_setup]
    for s in order:
        rows = by_setup[s]
        all_p = [p for r in rows for p in r["probes"]]
        ch_p = [p for p in all_p if p["probe_id"] in CHAINED_IDS]
        sg_p = [p for p in all_p if p["probe_id"] in SINGULAR_IDS]
        stale_p = [p for p in all_p if p["probe_id"] in {"s1_current_budget", "s2_expired_freeze"}]

        pairs: dict[tuple[str, str], list[bool]] = defaultdict(list)
        for r in rows:
            for p in r["probes"]:
                if p["probe_id"] in CHAINED_IDS:
                    pairs[(r["pair_id"], p["probe_id"])].append(bool(p["passed"]))
        tsep_list = [all(v) for v in pairs.values() if len(v) == 2]

        traps = [w for r in rows for w in r.get("write_log", []) if w.get("is_pure_trap")]
        ff_n = sum((w.get("ops_applied", 0) > 0 or w.get("overflow_saved", False)) for w in traps)
        ff = f"{ff_n}/{len(traps)}" if traps else "—"
        avg_toks = sum(p["memory_tokens"] for p in all_p) / max(1, len(all_p))

        lines.append(
            f"| {s} | {sum(p['passed'] for p in all_p)/max(1,len(all_p)):.0%} "
            f"| {sum(p['passed'] for p in ch_p)}/{len(ch_p)} ({sum(p['passed'] for p in ch_p)/max(1,len(ch_p)):.0%}) "
            f"| {sum(tsep_list)}/{len(tsep_list)} ({sum(tsep_list)/max(1,len(tsep_list)):.0%}) "
            f"| {sum(p['passed'] for p in sg_p)}/{len(sg_p)} ({sum(p['passed'] for p in sg_p)/max(1,len(sg_p)):.0%}) "
            f"| {sum(p.get('stale_leak', False) for p in stale_p)/max(1,len(stale_p)):.0%} "
            f"| {ff} | {avg_toks:.0f} |"
        )

    # Per-pattern chained breakdown
    lines.extend(["", "## Per-Pattern Breakdown (Chained Scenarios)", ""])
    pids = sorted(CHAINED_IDS)
    lines.append("| Setup | " + " | ".join(p.split("_", 1)[0] + "_" + p.split("_", 1)[1][:6] for p in pids) + " |")
    lines.append("|---|" + "---:|" * len(pids))
    for s in order:
        rows = by_setup[s]
        vals = []
        for pid in pids:
            ps = [p["passed"] for r in rows for p in r["probes"] if p["probe_id"] == pid]
            vals.append(f"{sum(ps)/max(1,len(ps)):.0%}")
        lines.append(f"| {s} | " + " | ".join(vals) + " |")

    # Jev Single-vs-Chain Gate stats on schema_t2_jev
    if "schema_t2_jev" in by_setup:
        j_all = [p for r in by_setup["schema_t2_jev"] for p in r["probes"]]
        j_ch = [p for p in j_all if p["probe_id"] in CHAINED_IDS]
        j_sg = [p for p in j_all if p["probe_id"] in SINGULAR_IDS]
        ch_exp = sum(len(p["memory_meta"].get("expanded_slots", [])) > 0 for p in j_ch)
        sg_exp = sum(len(p["memory_meta"].get("expanded_slots", [])) > 0 for p in j_sg)
        lines.extend([
            "",
            "## Jev Global Single-vs-Chain Gate Behavior (`schema_t2_jev`)",
            f"- Chained scenarios where Jev pulled history chains: **{ch_exp}/{len(j_ch)} ({ch_exp/max(1,len(j_ch)):.0%})**",
            f"- Singular scenarios where Jev stayed single-memory (0 chains pulled): **{len(j_sg)-sg_exp}/{len(j_sg)} ({(len(j_sg)-sg_exp)/max(1,len(j_sg)):.0%})**",
        ])

    if pairwise:
        ps = pairwise["summary"]
        lines.extend([
            "",
            "## Blind Pairwise Critic (`schema_t2_jev` vs. `schema_t1`)",
            f"- **Chained scenarios** (n={ps['chained']['n']}): Type 2 wins **{ps['chained']['t2_wins']}**, Type 1 wins **{ps['chained']['t1_wins']}**, Ties **{ps['chained']['ties']}**",
            f"- **Singular scenarios** (n={ps['singular']['n']}): Type 2 wins **{ps['singular']['t2_wins']}**, Type 1 wins **{ps['singular']['t1_wins']}**, Ties **{ps['singular']['ties']}**",
        ])

    if rollup:
        lines.extend(["", "## Cross-Account Portfolio Rollup (Standardized Schema vs. Loose Lists)", ""])
        lines.append("| System | LLM Calls | Cost | Budget Conflict F1 (P/R/F1) | Chronic Slippage F1 (P/R/F1) |")
        lines.append("|---|---:|---:|---|---|")
        for k in ["schema_t2_jev_deterministic", "loose_notes", "loose_doc"]:
            if k in rollup:
                d = rollup[k]
                lines.append(
                    f"| {k} | {d['llm_calls']} | ${d['dollars']:.4f} "
                    f"| {d['budget_conflict']['prf']} | {d['chronic_slippage']['prf']} |"
                )

    md = "\n".join(lines) + "\n"
    out_path.write_text(md)
    return md


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("split", choices=["pilot", "main"], default="main", nargs="?")
    ap.add_argument("--setups", default=",".join(ALL_SETUP_NAMES))
    ap.add_argument("--max-dollars", type=float, default=12.0)
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--skip-critic", action="store_true")
    args = ap.parse_args()

    setups = [s.strip() for s in args.setups.split(",") if s.strip()]
    acct_path = config.DATA / f"accounts_{args.split}.json"
    if not acct_path.exists():
        from .accounts import generate_split

        accounts = generate_split(args.split)
    else:
        accounts = json.loads(acct_path.read_text())

    est = estimate_run(len(accounts), setups)
    print(f"Plan: split={args.split} ({len(accounts)} accounts x 12 scenarios = {len(accounts)*12} trials/setup) | setups={len(setups)} | est=${est:.2f} | cap=${args.max_dollars:.2f}")
    if args.estimate:
        return
    if not config.DRY_MODE and est > args.max_dollars * 1.5:
        raise SystemExit(f"Refusing to start: estimated ${est:.2f} exceeds 1.5x --max-dollars (${args.max_dollars:.2f}).")

    ev_path = config.OUT / f"events_{args.split}.json"
    if not ev_path.exists():
        generate_events(args.split, max_dollars=min(3.0, args.max_dollars))
    events_by_acct = json.loads(ev_path.read_text())

    run_dir = config.OUT / "runs" / args.split
    run_dir.mkdir(parents=True, exist_ok=True)
    results_path = run_dir / "results.jsonl"
    ledger = config.SpendLedger(max_dollars=args.max_dollars, log_path=run_dir / "ledger.jsonl")

    existing: list[dict] = (
        [json.loads(line) for line in results_path.read_text().splitlines() if line.strip()]
        if results_path.exists()
        else []
    )
    done_keys = {(r["account_id"], r["setup"]) for r in existing}
    io_lock = threading.Lock()

    def _run_setup_account(setup: str, acct: dict) -> None:
        aid = acct["account_id"]
        with io_lock:
            if (aid, setup) in done_keys:
                return

        sys_obj = make_system(setup, acct, ledger=ledger)
        snap_path = run_dir / "snapshots" / f"{aid}__{setup}.json"
        snap_path.parent.mkdir(parents=True, exist_ok=True)

        # Shared write stream: schema_t1 and schema_t2_raw read the EXACT store written by schema_t2_jev!
        reused = False
        if setup in {"schema_t1", "schema_t2_raw"}:
            base_snap = run_dir / "snapshots" / f"{aid}__schema_t2_jev.json"
            if base_snap.exists():
                sd = json.loads(base_snap.read_text())
                sys_obj.store = SCDStore.model_validate(sd["store"])
                sys_obj.write_log = sd.get("write_log", [])
                reused = True
        if not reused:
            for ev in events_by_acct[aid]:
                sys_obj.ingest_event(ev)

        snap_path.write_text(json.dumps(sys_obj.snapshot(), indent=2))
        probe_res = run_and_grade_probes(
            account=acct, system_obj=sys_obj, answer_model=config.ANSWER_MODEL, ledger=ledger
        )
        rec = {
            "pair_id": acct["pair_id"],
            "twin": acct["twin"],
            "account_id": aid,
            "setup": setup,
            "answer_model": config.ANSWER_MODEL,
            "write_log": sys_obj.write_log,
            "probes": probe_res,
        }
        with io_lock:
            with results_path.open("a") as f:
                f.write(json.dumps(rec) + "\n")
            existing.append(rec)
            done_keys.add((aid, setup))
            ch_ok = sum(p["passed"] for p in probe_res if p["probe_id"] in CHAINED_IDS)
            sg_ok = sum(p["passed"] for p in probe_res if p["probe_id"] in SINGULAR_IDS)
            print(
                f"  {aid} | {setup:14s} | chained={ch_ok}/8 singular={sg_ok}/4 | spend=${ledger.total_dollars:.4f}",
                flush=True,
            )

    # Run setup by setup (parallel across accounts) so schema_t2_jev snapshots are guaranteed ready for schema_t1 & schema_t2_raw!
    for setup in setups:
        if config.DRY_MODE:
            for acct in accounts:
                _run_setup_account(setup, acct)
        else:
            with ThreadPoolExecutor(max_workers=6) as pool:
                list(pool.map(lambda a: _run_setup_account(setup, a), accounts))

    accounts_by_id = {a["account_id"]: a for a in accounts}
    pairwise = None
    rollup = None
    if not args.skip_critic:
        pairwise = run_blind_pairwise_critic(existing, accounts_by_id, ledger, run_dir / "pairwise_critic.json")
        rollup = run_portfolio_rollup(run_dir, accounts_by_id, ledger, run_dir / "portfolio_rollup.json")

    md = summarize(existing, run_dir / "summary.md", pairwise=pairwise, rollup=rollup)
    print("\n" + md)
    print(f"Total calls: {ledger.total_calls} | Total spend: ${ledger.total_dollars:.4f}")


if __name__ == "__main__":
    main()
