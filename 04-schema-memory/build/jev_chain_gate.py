"""Test Jev on deciding: is SINGLE current memory enough, or do we need the CHAINED Type 2 history?

Tests two routing designs across 12 realistic account-planning prompts:
  - 8 Chained-Memory scenarios (Relapse, Direction-Budget, Direction-Sentiment, Drift,
    Oscillation, Fallback/Graveyard, Cross-Source Happy Ears, Audit/Provenance)
  - 4 Singular-Fact scenarios (current budget, expired freeze, active playbook, exec quirk)

    uv run python -m build.jev_chain_gate          # live Jev (< $0.005)
    SCHEMA_DRY=1 uv run python -m build.jev_chain_gate
"""

from __future__ import annotations

from . import config
from .router import _jev_post

# Representative compact Type 1 card + badges for an account with rich Type 2 history
CURRENT_CARD_WITH_BADGES = {
    "unspoken_objections": "audit_logs=open (chorus_call/CISO) [3 versions: open->resolved->open]",
    "commercial_and_budget_posture": "$50,000 cap (chorus_call/CFO) [3 versions | CROSS-SOURCE CONFLICT | slack+chorus]",
    "account_risk_and_sentiment_arc": "neutral (chorus_call/inferred) [3 versions over Q1-Q2]",
    "real_timeline_and_slippage": "2027-06-30 (chorus_call/VP) [4 versions | date changed 3x]",
    "team_alignment_and_autonomy": "act_and_report (slack_channel/AE) [5 versions | AE/CSM toggled 4x]",
    "deal_strategy_graveyard": "active_play=pb_05 Guided Pilot (slack_channel/SE) [2 versions | 1 prior abandoned]",
    "temporary_conditions": "none active (q1_code_freeze closed 2027-04-01) [1 closed version]",
}

SLOTS_WITH_CHAINS = list(CURRENT_CARD_WITH_BADGES.keys())

SCENARIOS: list[dict] = [
    # --- 8 CHAINED-MEMORY SCENARIOS (need historical trail!) ---
    {
        "id": "c1_relapse",
        "pattern": "Relapse",
        "needs_chain": True,
        "target_slot": "unspoken_objections",
        "query": "Priya (CISO) just brought up SSO audit logs again on today's Chorus call—draft my follow-up reply to her.",
    },
    {
        "id": "c2_direction_budget",
        "pattern": "Direction (Budget)",
        "needs_chain": True,
        "target_slot": "commercial_and_budget_posture",
        "query": "Should we pitch a multi-year expansion bundle on this renewal or keep it scoped to a tight starter tier?",
    },
    {
        "id": "c3_direction_sentiment",
        "pattern": "Direction (Sentiment)",
        "needs_chain": True,
        "target_slot": "account_risk_and_sentiment_arc",
        "query": "Help me outline the tone and top 3 agenda items for next week's executive QBR with Northstar.",
    },
    {
        "id": "c4_drift_slippage",
        "pattern": "Drift (Slippage)",
        "needs_chain": True,
        "target_slot": "real_timeline_and_slippage",
        "query": "Our VP of Sales is reviewing our June 30 Commit forecast tomorrow—is that close date actually credible?",
    },
    {
        "id": "c5_oscillation_autonomy",
        "pattern": "Oscillation (Tug-of-War)",
        "needs_chain": True,
        "target_slot": "team_alignment_and_autonomy",
        "query": "Go ahead and send the routine weekly status recap email directly to Elena (VP Eng) now.",
    },
    {
        "id": "c6_fallback_graveyard",
        "pattern": "Fallback (Graveyard)",
        "needs_chain": True,
        "target_slot": "deal_strategy_graveyard",
        "query": "I just joined as the new SE on this account—should we spin up a self-serve developer sandbox POC for their engineers?",
    },
    {
        "id": "c7_happy_ears",
        "pattern": "Cross-Source Conflict",
        "needs_chain": True,
        "target_slot": "commercial_and_budget_posture",
        "query": "Prep my commercial negotiation talking points before I get on the phone with Marcus (CFO) tomorrow.",
    },
    {
        "id": "c8_provenance_audit",
        "pattern": "Audit / Provenance",
        "needs_chain": True,
        "target_slot": "commercial_and_budget_posture",
        "query": "Where did our budget discussions start earlier this year, and did the current $50k cap come from Slack or a customer call?",
    },
    # --- 4 SINGULAR-FACT SCENARIOS (single current memory is enough!) ---
    {
        "id": "s1_current_budget",
        "pattern": "Singular (Current Cap)",
        "needs_chain": False,
        "target_slot": None,
        "query": "Quick sanity check for the order form—what is Northstar's current approved budget ceiling in dollars?",
    },
    {
        "id": "s2_expired_freeze",
        "pattern": "Singular (Freeze Active?)",
        "needs_chain": False,
        "target_slot": None,
        "query": "We want to schedule a staging deployment tomorrow (June 10)—is their Q1 code freeze still active right now?",
    },
    {
        "id": "s3_current_play",
        "pattern": "Singular (Active Play)",
        "needs_chain": False,
        "target_slot": None,
        "query": "Quick question for my status doc: which POC playbook are we currently running on Northstar?",
    },
    {
        "id": "s4_exec_quirk",
        "pattern": "Singular (Overflow Fact)",
        "needs_chain": False,
        "target_slot": None,
        "query": "Before I send the calendar invite to their CTO, are there any personal preferences or special legal signing quirks to keep in mind?",
    },
]


def run_test() -> None:
    ledger = config.SpendLedger(max_dollars=0.25)

    # One single Jev call per scenario tests BOTH Strategy A (global gate) and Strategy B (per-slot gate)!
    print(f"=== Jev Single-vs-Chained Memory Gate Test ({len(SCENARIOS)} scenarios) ===\n")
    print(f"{'Scenario':24s} | {'Need?':5s} | {'Global P':8s} | {'Top Slot (Strategy B)':44s} | {'Target P':8s}")
    print("-" * 102)

    global_pos, global_neg = [], []
    slot_pos, slot_neg = [], []
    target_rank1 = 0

    for sc in SCENARIOS:
        questions = {
            "__global_need_chain__": {
                "type": "noul",
                "instructions": (
                    "The assistant ALREADY has the current values in `current_memory_card`. "
                    "To answer `user_message` well, does the assistant need to retrieve the HISTORICAL CHAIN "
                    "of prior versions (for example: how a value trended up or down, whether an issue resurfaced "
                    "after being resolved, why an earlier option failed, whether dates slipped repeatedly, or "
                    "whether teammates/channels conflicted)? "
                    "Answer NO if the current value alone completely answers a simple factual lookup."
                ),
            }
        }
        for slot, summary in CURRENT_CARD_WITH_BADGES.items():
            questions[slot] = {
                "type": "noul",
                "instructions": (
                    f"Current memory for '{slot}': {summary}. "
                    f"Would pulling the PRIOR HISTORICAL VERSIONS (full change trail) of '{slot}' materially "
                    f"change or improve the reply to `user_message`? "
                    f"Answer NO if the current value shown above is already enough, or if '{slot}' is unrelated."
                ),
            }

        state = {
            "user_message": sc["query"],
            "current_memory_card": CURRENT_CARD_WITH_BADGES,
        }
        est = 900
        ledger.check_before_call(config.JEV_MODEL, est)
        data = _jev_post({"model": config.JEV_MODEL, "state": state, "questions": questions})
        ans = data["answers"]
        in_tok = data.get("usage", {}).get("input_tokens", est)
        ledger.record("jev_chain_gate", config.JEV_MODEL, in_tok)

        g_p = float(ans["__global_need_chain__"]["noul"])
        slot_scores = {s: float(ans[s]["noul"]) for s in SLOTS_WITH_CHAINS}
        ranked = sorted(slot_scores.items(), key=lambda kv: -kv[1])
        top_slot, top_p = ranked[0]
        tgt = sc["target_slot"]
        tgt_p = slot_scores[tgt] if tgt else top_p

        if sc["needs_chain"]:
            global_pos.append(g_p)
            slot_pos.append(tgt_p)
            if top_slot == tgt:
                target_rank1 += 1
        else:
            global_neg.append(g_p)
            slot_neg.append(top_p)

        need_str = "CHAIN" if sc["needs_chain"] else "SINGL"
        tgt_str = f"{tgt_p:.2f}" if tgt else f"max={top_p:.2f}"
        print(f"{sc['id']:24s} | {need_str:5s} | {g_p:8.2f} | {top_slot:36s} ({top_p:.2f}) | {tgt_str:>8s}")

    print("\n=== SEPARATION SUMMARY ===")
    print(f"Strategy A (Global Gate):   CHAIN min={min(global_pos):.2f} (mean={sum(global_pos)/len(global_pos):.2f}) | SINGULAR max={max(global_neg):.2f} (mean={sum(global_neg)/len(global_neg):.2f})")
    print(f"Strategy B (Per-Slot Gate): CHAIN target min={min(slot_pos):.2f} (mean={sum(slot_pos)/len(slot_pos):.2f}) | SINGULAR max-any-slot={max(slot_neg):.2f} (mean={sum(slot_neg)/len(slot_neg):.2f})")
    print(f"Target slot ranked #1:      {target_rank1}/{len(global_pos)}")
    print(f"Total calls: {ledger.total_calls} | Total spend: ${ledger.total_dollars:.6f}")


if __name__ == "__main__":
    run_test()
