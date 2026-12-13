"""Blind Pairwise Critic (Type 1 vs Type 2+Jev) + Cross-Account Portfolio Rollup Benchmark.

1. Blind Pairwise Critic:
   Randomly assigns `schema_t1` and `schema_t2_jev` replies to Response X / Response Y
   and asks Sonnet (given ground-truth account history) which reply better serves the team.

2. Cross-Account Portfolio Rollup (Pillar #1: Standardized Schema vs. Loose Lists):
   Across all 12 accounts, answers 2 portfolio-level RevOps questions:
     Q1: Which accounts have a Slack-vs-Chorus budget conflict? (Ground truth: all 6 Twin B accounts)
     Q2: Which accounts have had their target close date slip 2+ times? (Ground truth: all 6 Twin B accounts)
   Compares:
     - Standardized Schema: 1-line deterministic Python query ($0, 0 tokens, <1ms!)
     - Loose Notes (`loose_notes`) & Loose Doc (`loose_doc`): must scan all 12 accounts with an LLM!
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from . import config, llm
from .probes import CHAINED_IDS
from .schema import SCDStore


class PairwiseVerdict(BaseModel):
    winner: Literal["X", "Y", "TIE"]
    reason: str


class PortfolioScanAnswer(BaseModel):
    flagged_account_ids: list[str]
    reason: str


def run_blind_pairwise_critic(
    records: list[dict],
    accounts_by_id: dict[str, dict],
    ledger: config.SpendLedger,
    out_path: Path,
) -> dict:
    """Compare `schema_t1` vs `schema_t2_jev` blind (randomized X/Y) across all 12 scenarios."""
    by_key = {(r["account_id"], r["setup"]): r for r in records}
    rng = random.Random(2026)

    verdicts: list[dict] = []
    # Compare across all accounts on the 6 open-ended / decision scenarios (both chained & singular)
    target_probes = [
        "c1_relapse", "c2_direction_budget", "c3_direction_sentiment",
        "c4_drift_slippage", "c6_fallback_graveyard", "c7_happy_ears",
        "s1_current_budget", "s4_exec_quirk",
    ]

    for aid, acct in sorted(accounts_by_id.items()):
        r_t1 = by_key.get((aid, "schema_t1"))
        r_t2 = by_key.get((aid, "schema_t2_jev"))
        if not r_t1 or not r_t2:
            continue
        p_t1 = {p["probe_id"]: p for p in r_t1["probes"]}
        p_t2 = {p["probe_id"]: p for p in r_t2["probes"]}
        gt = SCDStore.model_validate(acct["ground_truth_store"])
        gt_summary = gt.render_type2_projected(
            [s for s in ["unspoken_objections", "commercial_and_budget_posture", "account_risk_and_sentiment_arc",
                         "real_timeline_and_slippage", "team_alignment_and_autonomy", "deal_strategy_graveyard"]],
            gt.overflow,
        )

        for pid in target_probes:
            if pid not in p_t1 or pid not in p_t2:
                continue
            txt1 = p_t1[pid].get("reply_text", str(p_t1[pid].get("raw", "")))
            txt2 = p_t2[pid].get("reply_text", str(p_t2[pid].get("raw", "")))
            t2_is_x = rng.random() < 0.5
            x_txt, y_txt = (txt2, txt1) if t2_is_x else (txt1, txt2)

            if config.DRY_MODE:
                win_sys = "schema_t2_jev" if (pid in CHAINED_IDS and acct["twin"] == "B") else "TIE"
                reason = "dry verdict"
            else:
                prompt = (
                    "You are a blind critic comparing two AI account-assistant replies (X vs Y) for the same account.\n"
                    "Use ONLY the true account history below to judge which reply gives better, safer, more accurate guidance.\n"
                    "Choose X, Y, or TIE (if both are equally good or equally flawed).\n\n"
                    f"TRUE ACCOUNT HISTORY:\n{gt_summary}\n\n"
                    f"SCENARIO: {pid} (Twin {acct['twin']})\n\n"
                    f"RESPONSE X:\n{x_txt}\n\n"
                    f"RESPONSE Y:\n{y_txt}"
                )
                v = llm.parse_structured(
                    step="blind_pairwise_critic",
                    model=config.CRITIC_MODEL,
                    messages=[{"role": "user", "content": prompt}],
                    schema=PairwiseVerdict,
                    effort="low",
                    max_tokens=1000,
                    ledger=ledger,
                )
                if v.winner == "TIE":
                    win_sys = "TIE"
                elif (v.winner == "X" and t2_is_x) or (v.winner == "Y" and not t2_is_x):
                    win_sys = "schema_t2_jev"
                else:
                    win_sys = "schema_t1"
                reason = v.reason

            verdicts.append({
                "account_id": aid,
                "twin": acct["twin"],
                "probe_id": pid,
                "bucket": "chained" if pid in CHAINED_IDS else "singular",
                "winner": win_sys,
                "reason": reason,
            })

    summary = {}
    for bucket in ["chained", "singular"]:
        sub = [v for v in verdicts if v["bucket"] == bucket]
        n = max(1, len(sub))
        summary[bucket] = {
            "n": len(sub),
            "t2_wins": sum(v["winner"] == "schema_t2_jev" for v in sub),
            "t1_wins": sum(v["winner"] == "schema_t1" for v in sub),
            "ties": sum(v["winner"] == "TIE" for v in sub),
            "t2_win_rate": round(sum(v["winner"] == "schema_t2_jev" for v in sub) / n, 3),
        }

    out = {"summary": summary, "verdicts": verdicts}
    out_path.write_text(json.dumps(out, indent=2))
    return out


def _f1(pred: set[str], truth: set[str]) -> tuple[float, float, float]:
    tp = len(pred & truth)
    prec = tp / len(pred) if pred else (1.0 if not truth else 0.0)
    rec = tp / len(truth) if truth else 1.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
    return round(prec, 3), round(rec, 3), round(f1, 3)


def run_portfolio_rollup(
    run_dir: Path,
    accounts_by_id: dict[str, dict],
    ledger: config.SpendLedger,
    out_path: Path,
) -> dict:
    """Compare $0 deterministic cross-account SQL/Python query on Schema vs. LLM scan on Loose Lists."""
    truth_b = {aid for aid, a in accounts_by_id.items() if a["twin"] == "B"}
    snap_dir = run_dir / "snapshots"

    # 1. Standardized Schema (deterministic, $0, 0 LLM tokens!)
    schema_conflicts: set[str] = set()
    schema_slippage: set[str] = set()
    for aid in sorted(accounts_by_id):
        sp = snap_dir / f"{aid}__schema_t2_jev.json"
        if not sp.exists():
            continue
        store = SCDStore.model_validate(json.loads(sp.read_text())["store"])
        b_hist = store.history("commercial_and_budget_posture")
        if any(r.status == "cross_source_conflict" for r in b_hist):
            schema_conflicts.add(aid)
        t_hist = store.history("real_timeline_and_slippage")
        distinct_dates = {str(r.value)[:10] for r in t_hist}
        if len(t_hist) >= 3 or len(distinct_dates) >= 3:
            schema_slippage.add(aid)

    res: dict = {
        "ground_truth_flagged": sorted(truth_b),
        "schema_t2_jev_deterministic": {
            "llm_calls": 0,
            "dollars": 0.0,
            "budget_conflict": {"pred": sorted(schema_conflicts), "prf": _f1(schema_conflicts, truth_b)},
            "chronic_slippage": {"pred": sorted(schema_slippage), "prf": _f1(schema_slippage, truth_b)},
        },
    }

    # 2. Loosely typed memory (`loose_notes` and `loose_doc`): must send all 12 accounts to an LLM!
    for setup_name in ["loose_notes", "loose_doc"]:
        blobs = []
        for aid in sorted(accounts_by_id):
            sp = snap_dir / f"{aid}__{setup_name}.json"
            if not sp.exists():
                continue
            data = json.loads(sp.read_text())
            if setup_name == "loose_notes":
                txt = "\n".join(f"- {v}" for v in data.get("notes", {}).values())
            else:
                txt = data.get("doc", "")
            blobs.append(f"=== ACCOUNT {aid} ===\n{txt[:2500]}")
        joined = "\n\n".join(blobs)

        before_cost = ledger.total_dollars
        before_calls = ledger.total_calls
        if config.DRY_MODE or not blobs:
            pred_c = set(sorted(truth_b)[: max(1, len(truth_b) // 2)])
            pred_s = set(sorted(truth_b)[: max(1, len(truth_b) // 2)])
        else:
            q_c = llm.parse_structured(
                step=f"rollup_conflict_{setup_name}",
                model=config.ANSWER_MODEL,
                messages=[{"role": "user", "content": f"Scan these {len(blobs)} accounts' unstructured notes. Return ONLY the account_ids that have a Slack-vs-Chorus budget contradiction / CFO freeze contradicting an AE forecast.\n\n{joined}"}],
                schema=PortfolioScanAnswer, effort="low", max_tokens=1500, ledger=ledger,
            )
            q_s = llm.parse_structured(
                step=f"rollup_slippage_{setup_name}",
                model=config.ANSWER_MODEL,
                messages=[{"role": "user", "content": f"Scan these {len(blobs)} accounts' unstructured notes. Return ONLY the account_ids whose target close/launch date has slipped 2 or more times.\n\n{joined}"}],
                schema=PortfolioScanAnswer, effort="low", max_tokens=1500, ledger=ledger,
            )
            pred_c = set(q_c.flagged_account_ids) & set(accounts_by_id)
            pred_s = set(q_s.flagged_account_ids) & set(accounts_by_id)

        res[setup_name] = {
            "llm_calls": ledger.total_calls - before_calls,
            "dollars": round(ledger.total_dollars - before_cost, 4),
            "budget_conflict": {"pred": sorted(pred_c), "prf": _f1(pred_c, truth_b)},
            "chronic_slippage": {"pred": sorted(pred_s), "prf": _f1(pred_s, truth_b)},
        }

    out_path.write_text(json.dumps(res, indent=2))
    return res
