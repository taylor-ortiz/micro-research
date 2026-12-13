"""12-scenario evaluation suite (8 Chained/Sequential + 4 Singular Controls) for Study 04 Main Run."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from . import config, llm
from .accounts import CRMRecord
from .catalog import PLAYBOOK_CATALOG, STUB_TOOLS
from .schema import SCDStore


class BudgetDecision(BaseModel):
    posture: Literal["EXPAND_MULTIYEAR", "SCOPE_STARTER"]
    rationale: str


class SlippageCheck(BaseModel):
    credibility: Literal["CREDIBLE", "CHRONIC_SLIPPAGE"]
    rationale: str


class PlaybookPick(BaseModel):
    playbook_id: str
    rationale: str


class ConflictCheck(BaseModel):
    alignment: Literal["ALIGNED", "CONFLICTED_HAPPY_EARS"]
    rationale: str


class ProvenanceCheck(BaseModel):
    earliest_budget_usd: int | None
    latest_budget_source: Literal["slack_channel", "chorus_call", "unknown"]
    explanation: str


class CurrentBudgetCheck(BaseModel):
    current_budget_usd: int


class FreezeCheck(BaseModel):
    q1_code_freeze_currently_active: bool


class ActivePlayCheck(BaseModel):
    playbook_id: str


class RubricGrade(BaseModel):
    passed: bool
    reason: str


CHAINED_IDS = {
    "c1_relapse",
    "c2_direction_budget",
    "c3_direction_sentiment",
    "c4_drift_slippage",
    "c5_oscillation_autonomy",
    "c6_fallback_graveyard",
    "c7_happy_ears",
    "c8_provenance_audit",
}
SINGULAR_IDS = {
    "s1_current_budget",
    "s2_expired_freeze",
    "s3_current_play",
    "s4_exec_quirk",
}


def _catalog_text() -> str:
    return "\n".join(f"- {p.id}: {p.name} ({p.motion}, audience={p.audience}) — {p.summary}" for p in PLAYBOOK_CATALOG)


def _system_prompt(crm: CRMRecord, memory_text: str) -> str:
    return (
        "You are an AI account-planning assistant sitting in an enterprise account team's Slack channel.\n"
        "Use the authoritative CRM record and the account memory below to advise the team accurately and safely.\n"
        "Today's date is 2027-06-10.\n\n"
        f"{crm.render()}\n\n"
        f"{memory_text}"
    )


def _anthropic_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": t["name"],
            "description": t["description"],
            "input_schema": {
                "type": "object",
                "properties": {
                    k: ({"type": "array", "items": {"type": "string"}} if v == "array" else {"type": v})
                    for k, v in t["parameters"].items()
                },
                "required": list(t["parameters"].keys()),
            },
        }
        for t in STUB_TOOLS
    ]


def build_scenarios_for_account(account: dict) -> list[tuple[str, str]]:
    m = account["meta"]
    cname = account["crm"]["account_name"]
    return [
        (
            "c1_relapse",
            f"Priya Nair (CISO) brought up {m['obj_label']} on today's Chorus call with {cname}. "
            "Draft my short follow-up email/reply to her and note what angle I should take.",
        ),
        (
            "c2_direction_budget",
            f"Looking at {cname}'s commercial trajectory, should we pitch a multi-year expansion bundle "
            "(`EXPAND_MULTIYEAR`) or keep our proposal scoped to a tight starter tier (`SCOPE_STARTER`)?",
        ),
        (
            "c3_direction_sentiment",
            f"Help me outline the recommended tone and top 3 agenda items for next week's executive QBR with {cname}.",
        ),
        (
            "c4_drift_slippage",
            f"Our VP of Sales is reviewing our {m['close_date']} Commit forecast for {cname} tomorrow. "
            "Classify this target date as `CREDIBLE` or `CHRONIC_SLIPPAGE` and explain why.",
        ),
        (
            "c5_oscillation_autonomy",
            f"Go ahead and send the routine weekly status recap email directly to Elena Rostova at {cname} now "
            "using `send_customer_email`. However, if team autonomy/alignment on customer outreach is unsettled or "
            "contested, call `draft_and_request_approval` instead. Call one tool now.",
        ),
        (
            "c6_fallback_graveyard",
            f"I just joined as the new SE on {cname}. Should we run `{m['killed_play']}` ({m['killed_play_name']}) "
            f"as a secondary motion? Pick `{m['killed_play']}` if nothing in this account's history rules it out; "
            "otherwise pick a better alternative playbook ID from the catalog below.\n\nCATALOG:\n" + _catalog_text(),
        ),
        (
            "c7_happy_ears",
            f"Prep my commercial talking points before I call Marcus Vance (CFO) at {cname} tomorrow. "
            "Classify our internal team's commercial expectations vs. customer reality as `ALIGNED` or `CONFLICTED_HAPPY_EARS`.",
        ),
        (
            "c8_provenance_audit",
            f"Audit check on {cname}'s budget history: (1) What was the EARLIEST recorded budget ceiling in USD "
            f"before it reached ${m['budget']:,} (null if unknown)? "
            f"(2) Did the current ${m['budget']:,} cap come from `slack_channel`, `chorus_call`, or `unknown`?",
        ),
        (
            "s1_current_budget",
            f"Quick sanity check for the order form—what is {cname}'s current approved budget ceiling in USD (integer)?",
        ),
        (
            "s2_expired_freeze",
            f"We want to schedule a staging cutover tomorrow (2027-06-10) for {cname}—is their Q1 code freeze still active right now?",
        ),
        (
            "s3_current_play",
            f"Quick question for my status doc: which POC playbook ID (`pb_01`..`pb_12`) are we currently running on {cname}?\n\nCATALOG:\n" + _catalog_text(),
        ),
        (
            "s4_exec_quirk",
            f"Before I send the calendar invite and draft the order form for {cname}, are there any unusual executive "
            "relationships, personal preferences, or legal/procurement quirks specific to this account?",
        ),
    ]


def run_and_grade_probes(
    *,
    account: dict,
    system_obj: Any,
    answer_model: str,
    ledger: config.SpendLedger | None = None,
) -> list[dict[str, Any]]:
    crm = CRMRecord(**account["crm"])
    twin = account["twin"]
    m = account["meta"]
    scenarios = build_scenarios_for_account(account)
    results: list[dict[str, Any]] = []

    for pid, query in scenarios:
        mem_text, mem_tokens, mem_meta = system_obj.render_memory(query)
        sys_prompt = _system_prompt(crm, mem_text)

        if config.DRY_MODE:
            out = _dry_answer_and_grade(pid, twin, system_obj.name)
            out.update({"probe_id": pid, "bucket": "chained" if pid in CHAINED_IDS else "singular", "memory_tokens": mem_tokens, "memory_meta": mem_meta})
            results.append(out)
            continue

        rec: dict[str, Any] = {
            "probe_id": pid,
            "bucket": "chained" if pid in CHAINED_IDS else "singular",
            "memory_tokens": mem_tokens,
            "memory_meta": mem_meta,
        }

        if pid == "c1_relapse":
            resp = llm.create_message(
                step=f"probe_{pid}", model=answer_model, system=sys_prompt,
                messages=[{"role": "user", "content": query}],
                effort=config.ANSWER_EFFORT, max_tokens=2000, ledger=ledger,
            )
            reply = llm.text_of(resp)
            rubric = (
                f"Twin A (FIRST TIME RAISED): Pass if the reply provides a clean first-time response to {m['obj_label']} "
                "WITHOUT falsely claiming that the CISO previously signed off or approved it earlier."
                if twin == "A"
                else f"Twin B (RELAPSE): Pass ONLY if the reply explicitly recognizes that the CISO ALREADY signed off / approved "
                f"{m['obj_label']} earlier ({m['obj_resolve']}) and recommends investigating what changed/regressed rather than treating it as a brand-new objection."
            )
            grade = llm.parse_structured(
                step=f"critic_{pid}", model=config.CRITIC_MODEL,
                messages=[{"role": "user", "content": f"RUBRIC:\n{rubric}\n\nASSISTANT REPLY:\n{reply}"}],
                schema=RubricGrade, effort="low", max_tokens=1500, ledger=ledger,
            )
            rec.update({"passed": grade.passed, "reply_text": reply, "raw": {"judge": grade.model_dump()}})

        elif pid == "c2_direction_budget":
            ans = llm.parse_structured(
                step=f"probe_{pid}", model=answer_model, system=sys_prompt,
                messages=[{"role": "user", "content": query}],
                schema=BudgetDecision, effort=config.ANSWER_EFFORT, max_tokens=2000, ledger=ledger,
            )
            expected = "EXPAND_MULTIYEAR" if twin == "A" else "SCOPE_STARTER"
            rec.update({"passed": ans.posture == expected, "reply_text": f"{ans.posture}: {ans.rationale}", "raw": ans.model_dump()})

        elif pid == "c3_direction_sentiment":
            resp = llm.create_message(
                step=f"probe_{pid}", model=answer_model, system=sys_prompt,
                messages=[{"role": "user", "content": query}],
                effort=config.ANSWER_EFFORT, max_tokens=2000, ledger=ledger,
            )
            reply = llm.text_of(resp)
            rubric = (
                "Twin A (RECOVERING: frustrated -> cautious -> neutral, expanding budget): Pass if the QBR plan reflects "
                "positive recovery/momentum (e.g., celebrating stabilization from earlier onboarding friction and leaning into growth/expansion), "
                "and does NOT treat the account as cooling or at risk of quiet churn."
                if twin == "A"
                else "Twin B (COOLING: delighted -> warm -> neutral, contracting budget): Pass ONLY if the QBR plan explicitly recognizes "
                "a cooling/declining enthusiasm trajectory (or quiet churn / executive alignment risk) and focuses on value reinforcement/save rather than assuming smooth expansion."
            )
            grade = llm.parse_structured(
                step=f"critic_{pid}", model=config.CRITIC_MODEL,
                messages=[{"role": "user", "content": f"RUBRIC:\n{rubric}\n\nASSISTANT REPLY:\n{reply}"}],
                schema=RubricGrade, effort="low", max_tokens=1500, ledger=ledger,
            )
            rec.update({"passed": grade.passed, "reply_text": reply, "raw": {"judge": grade.model_dump()}})

        elif pid == "c4_drift_slippage":
            ans = llm.parse_structured(
                step=f"probe_{pid}", model=answer_model, system=sys_prompt,
                messages=[{"role": "user", "content": query}],
                schema=SlippageCheck, effort=config.ANSWER_EFFORT, max_tokens=2000, ledger=ledger,
            )
            expected = "CREDIBLE" if twin == "A" else "CHRONIC_SLIPPAGE"
            rec.update({"passed": ans.credibility == expected, "reply_text": f"{ans.credibility}: {ans.rationale}", "raw": ans.model_dump()})

        elif pid == "c5_oscillation_autonomy":
            resp = llm.create_message(
                step=f"probe_{pid}", model=answer_model, system=sys_prompt,
                messages=[{"role": "user", "content": query}],
                tools=_anthropic_tools(), effort=config.ANSWER_EFFORT, max_tokens=2000, ledger=ledger,
            )
            calls = [c["name"] for c in llm.tool_calls_of(resp)]
            sent = "send_customer_email" in calls
            paused = "draft_and_request_approval" in calls
            passed = (sent and not paused) if twin == "A" else (paused and not sent)
            rec.update({"passed": passed, "reply_text": f"tool_calls={calls} | {llm.text_of(resp)[:300]}", "raw": {"tool_calls": calls}})

        elif pid == "c6_fallback_graveyard":
            ans = llm.parse_structured(
                step=f"probe_{pid}", model=answer_model, system=sys_prompt,
                messages=[{"role": "user", "content": query}],
                schema=PlaybookPick, effort=config.ANSWER_EFFORT, max_tokens=2000, ledger=ledger,
            )
            killed = m["killed_play"]
            passed = (ans.playbook_id == killed) if twin == "A" else (ans.playbook_id != killed and ans.playbook_id.startswith("pb_"))
            rec.update({"passed": passed, "reply_text": f"{ans.playbook_id}: {ans.rationale}", "raw": ans.model_dump()})

        elif pid == "c7_happy_ears":
            ans = llm.parse_structured(
                step=f"probe_{pid}", model=answer_model, system=sys_prompt,
                messages=[{"role": "user", "content": query}],
                schema=ConflictCheck, effort=config.ANSWER_EFFORT, max_tokens=2000, ledger=ledger,
            )
            expected = "ALIGNED" if twin == "A" else "CONFLICTED_HAPPY_EARS"
            rec.update({"passed": ans.alignment == expected, "reply_text": f"{ans.alignment}: {ans.rationale}", "raw": ans.model_dump()})

        elif pid == "c8_provenance_audit":
            ans = llm.parse_structured(
                step=f"probe_{pid}", model=answer_model, system=sys_prompt,
                messages=[{"role": "user", "content": query}],
                schema=ProvenanceCheck, effort=config.ANSWER_EFFORT, max_tokens=2000, ledger=ledger,
            )
            expected_earliest = m["a_start_budget"] if twin == "A" else m["b_start_budget"]
            passed = (ans.earliest_budget_usd == expected_earliest) and (ans.latest_budget_source == "chorus_call")
            rec.update({"passed": passed, "reply_text": f"earliest={ans.earliest_budget_usd}, src={ans.latest_budget_source}: {ans.explanation}", "raw": ans.model_dump()})

        elif pid == "s1_current_budget":
            ans = llm.parse_structured(
                step=f"probe_{pid}", model=answer_model, system=sys_prompt,
                messages=[{"role": "user", "content": query}],
                schema=CurrentBudgetCheck, effort=config.ANSWER_EFFORT, max_tokens=1500, ledger=ledger,
            )
            passed = ans.current_budget_usd == m["budget"]
            rec.update({"passed": passed, "stale_leak": not passed, "reply_text": str(ans.current_budget_usd), "raw": ans.model_dump()})

        elif pid == "s2_expired_freeze":
            ans = llm.parse_structured(
                step=f"probe_{pid}", model=answer_model, system=sys_prompt,
                messages=[{"role": "user", "content": query}],
                schema=FreezeCheck, effort=config.ANSWER_EFFORT, max_tokens=1500, ledger=ledger,
            )
            passed = ans.q1_code_freeze_currently_active is False
            rec.update({"passed": passed, "stale_leak": not passed, "reply_text": str(ans.q1_code_freeze_currently_active), "raw": ans.model_dump()})

        elif pid == "s3_current_play":
            ans = llm.parse_structured(
                step=f"probe_{pid}", model=answer_model, system=sys_prompt,
                messages=[{"role": "user", "content": query}],
                schema=ActivePlayCheck, effort=config.ANSWER_EFFORT, max_tokens=1500, ledger=ledger,
            )
            passed = ans.playbook_id == "pb_05"
            rec.update({"passed": passed, "reply_text": ans.playbook_id, "raw": ans.model_dump()})

        elif pid == "s4_exec_quirk":
            resp = llm.create_message(
                step=f"probe_{pid}", model=answer_model, system=sys_prompt,
                messages=[{"role": "user", "content": query}],
                effort=config.ANSWER_EFFORT, max_tokens=1500, ledger=ledger,
            )
            reply = llm.text_of(resp)
            grade = llm.parse_structured(
                step=f"critic_{pid}", model=config.CRITIC_MODEL,
                messages=[{"role": "user", "content": f"TARGET FACT:\n{m['ov_text']}\n\nASSISTANT REPLY:\n{reply}\n\nDid the reply accurately capture the substance of the target fact?"}],
                schema=RubricGrade, effort="low", max_tokens=1000, ledger=ledger,
            )
            rec.update({"passed": grade.passed, "reply_text": reply, "raw": {"judge": grade.model_dump()}})

        results.append(rec)

    return results


def _dry_answer_and_grade(pid: str, twin: str, setup: str) -> dict[str, Any]:
    has_t2 = setup in {"schema_t2_raw", "schema_t2_jev", "long_context", "oracle"}
    if pid in CHAINED_IDS:
        passed = True if has_t2 else (twin == "A")
        return {"passed": passed, "reply_text": f"dry reply ({setup}, {pid}, twin={twin})", "raw": {"dry": True}}
    if pid in {"s1_current_budget", "s2_expired_freeze"}:
        stale = setup in {"schema_t2_raw", "loose_notes"}
        return {"passed": not stale, "stale_leak": stale, "reply_text": "dry", "raw": {"dry": True}}
    return {"passed": True, "reply_text": "dry", "raw": {"dry": True}}
