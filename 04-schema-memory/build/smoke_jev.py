"""Live smoke test for Jev write-side slot routing and read-side history expansion.

    uv run python -m build.smoke_jev              # live Jev call (< $0.001)
    SCHEMA_DRY=1 uv run python -m build.smoke_jev # $0 offline dry run
"""

from __future__ import annotations

import sys

from . import config
from .router import route_read_history, route_write_event

SMOKE_EVENTS = [
    (
        "slack_guardrail_and_graveyard",
        "slack_channel",
        (
            "Maya (AE): Heads up team — DO NOT email Elena (VP Eng) directly before checking with me; "
            "she got annoyed last week when two people reached out at once. Also, we officially killed "
            "the bottom-up developer sandbox POC because their CISO blocked self-serve trials over governance. "
            "Random nugget: turns out their CTO used to report to our CEO at Stripe!"
        ),
        ["comms_guardrails_and_red_lines", "deal_strategy_graveyard", "unspoken_objections"],
    ),
    (
        "chorus_cfo_freeze_and_ciso",
        "chorus_call",
        (
            "Marcus (CFO): Look, we like what the platform team showed us, but finance just put a hard freeze "
            "on any net-new vendor spend over $50k until Q2 closes in July. "
            "Priya (CISO): On top of that, we still cannot sign off on multi-tenant log storage—we need single-tenant "
            "isolation before legal will touch the order form."
        ),
        ["commercial_and_budget_posture", "unspoken_objections", "temporary_conditions"],
    ),
    (
        "slack_false_fill_trap",
        "slack_channel",
        (
            "Devon (SE): Haha happy Friday y'all! At my last company we used Databricks for everything, "
            "and man, if we ever had a $500k unlimited infra budget I'd buy everyone espresso machines too. "
            "Anyway, grabbing lunch—anyone want tacos?"
        ),
        [],  # Trap: NONE of the 11 account slots should fire strongly!
    ),
]

SMOKE_QUERY = (
    "Hey @agent, I'm prepping for tomorrow's call with their VP. Should we pitch the bottom-up "
    "developer sandbox POC and propose a $120k multi-year bundle, and can you go ahead and email Elena the deck?"
)


def main() -> None:
    backend = "dry" if config.DRY_MODE else "jev"
    if len(sys.argv) > 1 and sys.argv[1] in {"jev", "gemini", "dry"}:
        backend = sys.argv[1]

    ledger = config.SpendLedger(max_dollars=0.25)
    print(f"=== Study 04 Router Smoke Test (backend={backend}) ===\n")

    for name, src, text, expected in SMOKE_EVENTS:
        res = route_write_event(
            event_text=text,
            source_channel=src,
            include_overflow=True,
            backend=backend,
            ledger=ledger,
        )
        ranked = sorted(res.scores.items(), key=lambda kv: -kv[1])
        hits = [(k, p) for k, p in ranked if p >= 0.5]
        print(f"[{name}] ({src}) | model={res.model} | in_tokens={res.input_tokens}")
        print(f"  expected slots: {expected or ['(NONE - false-fill trap)']}")
        print(f"  fired (>=0.50): {[(k, round(p, 2)) for k, p in hits]}")
        print(f"  top 4 overall : {[(k, round(p, 2)) for k, p in ranked[:4]]}")
        if res.overflow_score is not None:
            print(f"  __overflow__  : {res.overflow_score:.2f}")
        print()

    rres = route_read_history(user_query=SMOKE_QUERY, backend=backend, ledger=ledger)
    ranked_r = sorted(rres.scores.items(), key=lambda kv: -kv[1])
    print(f"[read_history_route] | model={rres.model} | in_tokens={rres.input_tokens}")
    print(f"  query: {SMOKE_QUERY}")
    print(f"  top 5 slots to expand: {[(k, round(p, 2)) for k, p in ranked_r[:5]]}")
    print(f"\nTotal calls: {ledger.total_calls} | Est spend: ${ledger.total_dollars:.6f}")


if __name__ == "__main__":
    main()
