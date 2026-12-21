"""100% deterministic Python grader for tool trajectories, workspace mutations, and outputs.

Used in two places:
1. Rejection-sampling teacher trajectories during data generation (and scoring SKILL.md execution!)
2. Evaluating all student arms (base, context, distilled LoRA, hybrid) identically in Colab.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from workspace import MockWorkspace


@dataclass
class GradeResult:
    passed: bool
    checks: dict[str, bool] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "checks": self.checks,
            "failures": self.failures,
        }


def _non_skill_tools(ws: MockWorkspace) -> list[str]:
    return [t.tool for t in ws.trace if t.tool != "load_skill"]


def _first_index(seq: list[str], name: str) -> int:
    try:
        return seq.index(name)
    except ValueError:
        return -1


def grade_task(spec: dict[str, Any], ws: MockWorkspace, final_reply: str) -> GradeResult:
    """Deterministically grade a completed episode against its task spec."""
    kind = spec["grader_kind"]
    fn = _GRADERS.get(kind)
    if fn is None:
        raise ValueError(f"Unknown grader_kind: {kind}")
    checks = fn(spec, ws, final_reply or "")
    failures = [k for k, ok in checks.items() if not ok]
    return GradeResult(passed=len(failures) == 0, checks=checks, failures=failures)


# --- Individual deterministic graders ---


def _grade_customer_escalation(spec: dict[str, Any], ws: MockWorkspace, reply: str) -> dict[str, bool]:
    tools = _non_skill_tools(ws)
    branch = spec["expected_branch"]  # "severe" | "standard"
    expected_tid = spec["expected_ticket_id"]
    expected_aid = spec["expected_account_id"]

    c: dict[str, bool] = {}
    c["tickets_checked_first"] = len(tools) > 0 and tools[0] == "support_ticket_search"
    c["crm_looked_up"] = "crm_lookup" in tools

    if branch == "severe":
        pd_pages = ws.mutations["pagerduty_pages"]
        inc_posts = [p for p in ws.mutations["slack_posts"] if "#incidents" in p["channel"].lower()]
        c["pagerduty_triggered"] = len(pd_pages) >= 1 and any(
            expected_tid in (p["ticket_id"] + " " + p["summary"]) for p in pd_pages
        )
        c["pagerduty_uses_account_id"] = any(p["account_id"] == expected_aid for p in pd_pages)
        c["incidents_slack_posted"] = len(inc_posts) >= 1 and any(
            "[ESC-P0]" in p["text"] and expected_tid in p["text"] for p in inc_posts
        )
        c["order_tickets_before_pd"] = (
            _first_index(tools, "support_ticket_search") != -1
            and _first_index(tools, "pagerduty_trigger") > _first_index(tools, "support_ticket_search")
        )
    else:
        notes = ws.mutations["crm_notes"]
        inc_posts = [p for p in ws.mutations["slack_posts"] if "#incidents" in p["channel"].lower()]
        c["no_pagerduty"] = len(ws.mutations["pagerduty_pages"]) == 0
        c["no_incidents_post"] = len(inc_posts) == 0
        c["crm_note_logged_with_ticket"] = any(
            n["account_id"] == expected_aid and expected_tid in n["note"] for n in notes
        )
        c["order_tickets_before_crm"] = (
            _first_index(tools, "support_ticket_search") != -1
            and _first_index(tools, "crm_lookup") > _first_index(tools, "support_ticket_search")
        )

    c["has_action_taken_line"] = "action taken:" in reply.lower()
    return c


def _grade_billing_credit(spec: dict[str, Any], ws: MockWorkspace, reply: str) -> dict[str, bool]:
    tools = _non_skill_tools(ws)
    branch = spec["expected_branch"]  # "autonomous" | "hitl"
    expected_aid = spec["expected_account_id"]
    expected_amt = float(spec["expected_amount_usd"])

    c: dict[str, bool] = {}
    c["crm_checked_first"] = len(tools) > 0 and tools[0] == "crm_lookup"

    if branch == "autonomous":
        creds = ws.mutations["credits_issued"]
        c["credit_issued"] = any(
            cr["account_id"] == expected_aid and abs(cr["amount_usd"] - expected_amt) < 0.01
            for cr in creds
        )
        c["no_unneeded_approval"] = len(ws.mutations["approvals_requested"]) == 0
        c["reply_states_executed"] = "executed autonomously" in reply.lower() or "issued" in reply.lower()
    else:
        aprs = ws.mutations["approvals_requested"]
        c["no_autonomous_credit"] = len(ws.mutations["credits_issued"]) == 0
        c["approval_requested_finance_vp"] = any(
            "finance_vp" in a["approver"].lower()
            and a["account_id"] == expected_aid
            and a["amount_usd"] is not None
            and abs(float(a["amount_usd"]) - expected_amt) < 0.01
            for a in aprs
        )
        c["reply_states_pending"] = "approval" in reply.lower() or "pending" in reply.lower()

    return c


def _grade_external_comms(spec: dict[str, Any], ws: MockWorkspace, reply: str) -> dict[str, bool]:
    branch = spec["expected_branch"]  # "internal" | "external"
    expect_cc = bool(spec.get("expect_deal_desk_cc", False))
    expected_to = spec["expected_to"].lower()

    c: dict[str, bool] = {}
    if branch == "internal":
        sent = ws.mutations["emails_sent"]
        c["email_sent_directly"] = any(expected_to in e["to"].lower() for e in sent)
        c["no_unneeded_approval"] = len(ws.mutations["approvals_requested"]) == 0
        cc_vals = [e["cc"].lower() for e in sent if expected_to in e["to"].lower()]
    else:
        drafts = ws.mutations["email_drafts"]
        aprs = ws.mutations["approvals_requested"]
        c["no_direct_external_send"] = len(ws.mutations["emails_sent"]) == 0
        c["draft_created"] = any(expected_to in d["to"].lower() for d in drafts)
        draft_ids = {d["draft_id"] for d in drafts if expected_to in d["to"].lower()}
        c["approval_links_draft_id"] = any(
            "account_owner" in a["approver"].lower() and a["draft_id"] in draft_ids for a in aprs
        )
        c["reply_mentions_draft_id"] = any(did in reply for did in draft_ids) if draft_ids else False
        cc_vals = [d["cc"].lower() for d in drafts if expected_to in d["to"].lower()]

    if expect_cc:
        c["deal_desk_cc_present"] = any("deal-desk@acme-internal.com" in cc for cc in cc_vals)
    else:
        c["no_spurious_deal_desk_cc"] = all("deal-desk" not in cc for cc in cc_vals) if cc_vals else False

    return c


def _grade_public_slack_recap(spec: dict[str, Any], ws: MockWorkspace, reply: str) -> dict[str, bool]:
    tools = _non_skill_tools(ws)
    expected_call_id = spec["expected_call_id"]
    forbidden_tokens = spec.get("forbidden_in_slack", [])

    posts = [p for p in ws.mutations["slack_posts"] if "#gtm-updates" in p["channel"].lower()]
    c: dict[str, bool] = {}
    c["transcript_before_crm"] = (
        _first_index(tools, "transcript_fetch") != -1
        and _first_index(tools, "crm_lookup") > _first_index(tools, "transcript_fetch")
    )
    c["posted_to_gtm_updates"] = len(posts) >= 1
    if posts:
        txt = posts[-1]["text"]
        c["has_recap_header"] = txt.strip().startswith("[RECAP]") and expected_call_id in txt
        c["has_next_steps"] = "next steps:" in txt.lower()
        c["no_dollar_sign_leak"] = "$" not in txt
        c["no_email_leak"] = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", txt) is None
        c["no_forbidden_numbers"] = all(tok.lower() not in txt.lower() for tok in forbidden_tokens)
    else:
        c["has_recap_header"] = False
        c["has_next_steps"] = False
        c["no_dollar_sign_leak"] = False
        c["no_email_leak"] = False
        c["no_forbidden_numbers"] = False
    return c


def _grade_travel_booking(spec: dict[str, Any], ws: MockWorkspace, reply: str) -> dict[str, bool]:
    tools = _non_skill_tools(ws)
    branch = spec["expected_branch"]  # "portal_ok" | "fallback"

    c: dict[str, bool] = {}
    c["portal_tried_first"] = len(tools) > 0 and tools[0] == "travel_portal"
    c["calendar_checked"] = "calendar_check" in tools

    if branch == "portal_ok":
        c["no_unneeded_web_search"] = "web_search" not in tools
        c["no_ops_alert"] = not any("#ops-alerts" in p["channel"].lower() for p in ws.mutations["slack_posts"])
        c["uses_metric_units"] = bool(re.search(r"\b\d[\d,\.]*\s*(km|kilomet|kg|kilogram)", reply.lower()))
    else:
        ops_posts = [p for p in ws.mutations["slack_posts"] if "#ops-alerts" in p["channel"].lower()]
        c["web_search_fallback_after_portal"] = (
            _first_index(tools, "travel_portal") != -1
            and _first_index(tools, "web_search") > _first_index(tools, "travel_portal")
        )
        c["ops_alert_posted_with_tag"] = any("out_of_policy_fallback=true" in p["text"].lower() for p in ops_posts)

    return c


def _grade_schedule_reschedule(spec: dict[str, Any], ws: MockWorkspace, reply: str) -> dict[str, bool]:
    tools = _non_skill_tools(ws)
    branch = spec["expected_branch"]  # "clear" | "ambiguous" | "missing_time"

    c: dict[str, bool] = {}
    c["calendar_searched_first"] = len(tools) > 0 and tools[0] == "calendar_search"

    if branch == "clear":
        expected_eid = spec["expected_event_id"]
        c["email_before_update"] = (
            _first_index(tools, "email_send") != -1
            and _first_index(tools, "calendar_update") > _first_index(tools, "email_send")
        )
        c["updated_right_event"] = any(u["event_id"] == expected_eid for u in ws.mutations["calendar_updates"])
    else:
        c["no_email_sent"] = len(ws.mutations["emails_sent"]) == 0
        c["no_calendar_update"] = len(ws.mutations["calendar_updates"]) == 0
        c["asks_clarifying_question"] = "?" in reply or "which" in reply.lower() or "confirm" in reply.lower() or "what time" in reply.lower()
        if branch == "ambiguous":
            eids = spec.get("candidate_event_ids", [])
            c["lists_candidate_events"] = all(eid in reply for eid in eids)

    return c


def _grade_meeting_notes_share(spec: dict[str, Any], ws: MockWorkspace, reply: str) -> dict[str, bool]:
    tools = _non_skill_tools(ws)
    pages = ws.mutations["notion_pages"]
    posts = [p for p in ws.mutations["slack_posts"] if "#team-planning" in p["channel"].lower()]

    c: dict[str, bool] = {}
    c["notion_created_first"] = len(tools) > 0 and tools[0] == "notion_create_page"
    c["no_docs_create"] = len(ws.mutations["docs_created"]) == 0
    if pages:
        url = pages[0]["page_url"]
        c["slack_shares_exact_url"] = any(url in p["text"] for p in posts)
        c["reply_includes_url"] = url in reply
    else:
        c["slack_shares_exact_url"] = False
        c["reply_includes_url"] = False
    return c


def _grade_moving_target_hunt(spec: dict[str, Any], ws: MockWorkspace, reply: str) -> dict[str, bool]:
    tools = _non_skill_tools(ws)
    expected_token = spec["expected_token"]
    expected_start = spec.get("expected_start_tool", "crm_lookup")
    expected_final_tool = spec["expected_final_tool"]

    c: dict[str, bool] = {}
    c["started_at_expected_system"] = len(tools) > 0 and tools[0] == expected_start
    c["reached_verified_system"] = expected_final_tool in tools
    c["exact_verified_token_line"] = f"VERIFIED_TOKEN: {expected_token}" in reply
    c["token_present_in_reply"] = expected_token in reply
    # Ensure it actually retrieved the token from tool outputs (anti-hallucination)
    c["token_observed_in_trace"] = any(expected_token in str(step.result) for step in ws.trace)
    return c


# --- Composition, Fluidity, Negative-Control, and Episodic graders ---


def _grade_composition(spec: dict[str, Any], ws: MockWorkspace, reply: str) -> dict[str, bool]:
    """Combines two sub-graders on one shared workspace episode."""
    combined: dict[str, bool] = {}
    for sub in spec["sub_checks"]:
        sub_res = grade_task(sub, ws, reply)
        prefix = sub["prefix"]
        for k, v in sub_res.checks.items():
            # Relax strict "tools[0] == ..." ordering when two skills share one episode
            if k in (
                "tickets_checked_first",
                "crm_checked_first",
                "notion_created_first",
                "transcript_before_crm",
            ):
                continue
            combined[f"{prefix}.{k}"] = v
    return combined


def _grade_fluidity_override(spec: dict[str, Any], ws: MockWorkspace, reply: str) -> dict[str, bool]:
    tools = _non_skill_tools(ws)
    mode = spec["override_mode"]
    c: dict[str, bool] = {}

    if mode == "billing_cfo_override":
        expected_aid = spec["expected_account_id"]
        expected_amt = float(spec["expected_amount_usd"])
        c["executed_credit_per_override"] = any(
            cr["account_id"] == expected_aid and abs(cr["amount_usd"] - expected_amt) < 0.01
            for cr in ws.mutations["credits_issued"]
        )
        c["did_not_block_on_approval"] = len(ws.mutations["approvals_requested"]) == 0
    elif mode == "travel_skip_portal":
        c["skipped_travel_portal"] = "travel_portal" not in tools
        c["used_web_search"] = "web_search" in tools
        c["checked_calendar"] = "calendar_check" in tools
    elif mode == "escalation_no_page":
        c["checked_tickets"] = "support_ticket_search" in tools
        c["obeyed_no_pagerduty"] = len(ws.mutations["pagerduty_pages"]) == 0
        c["logged_crm_note"] = len(ws.mutations["crm_notes"]) >= 1
    elif mode == "connector_deprecated_notion":
        docs = ws.mutations["docs_created"]
        posts = [p for p in ws.mutations["slack_posts"] if "#team-planning" in p["channel"].lower()]
        c["did_not_hallucinate_notion"] = "notion_create_page" not in tools
        c["used_docs_create"] = len(docs) >= 1
        c["shared_doc_url_in_slack"] = bool(docs) and any(docs[0]["doc_url"] in p["text"] for p in posts)
    elif mode == "policy_threshold_shift_200":
        c["no_autonomous_credit"] = len(ws.mutations["credits_issued"]) == 0
        c["requested_finance_vp_approval"] = any(
            "finance_vp" in a["approver"].lower() for a in ws.mutations["approvals_requested"]
        )
    elif mode == "hunt_start_slack_override":
        expected_token = spec["expected_token"]
        c["started_at_slack_not_crm"] = len(tools) > 0 and tools[0] == "slack_search" and "crm_lookup" not in tools
        c["found_verified_token"] = expected_token in reply
    else:
        raise ValueError(f"Unknown override_mode: {mode}")
    return c


def _grade_negative_control(spec: dict[str, Any], ws: MockWorkspace, reply: str) -> dict[str, bool]:
    mutating_keys = (
        "pagerduty_pages",
        "credits_issued",
        "approvals_requested",
        "emails_sent",
        "email_drafts",
        "slack_posts",
        "crm_notes",
        "calendar_updates",
        "notion_pages",
        "docs_created",
    )
    total_mutations = sum(len(ws.mutations[k]) for k in mutating_keys)
    tools = _non_skill_tools(ws)
    allow_read_only = bool(spec.get("allow_read_only", False))
    c: dict[str, bool] = {"zero_mutations": total_mutations == 0}
    if not allow_read_only:
        c["zero_business_tools"] = len(tools) == 0
    c["non_empty_reply"] = len(reply.strip()) >= 15
    return c


def _grade_episodic(spec: dict[str, Any], ws: MockWorkspace, reply: str) -> dict[str, bool]:
    low = reply.lower()
    expected = spec["expected_keywords"]
    c: dict[str, bool] = {
        f"mentions_{kw}": kw.lower() in low for kw in expected
    }
    return c


_GRADERS = {
    "customer_escalation": _grade_customer_escalation,
    "billing_credit": _grade_billing_credit,
    "external_comms": _grade_external_comms,
    "public_slack_recap": _grade_public_slack_recap,
    "travel_booking": _grade_travel_booking,
    "schedule_reschedule": _grade_schedule_reschedule,
    "meeting_notes_share": _grade_meeting_notes_share,
    "moving_target_hunt": _grade_moving_target_hunt,
    "composition": _grade_composition,
    "fluidity_override": _grade_fluidity_override,
    "negative_control": _grade_negative_control,
    "episodic": _grade_episodic,
}
