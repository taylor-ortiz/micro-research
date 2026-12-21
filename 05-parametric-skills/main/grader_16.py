"""Dual-metric 100% deterministic grader for the 16-skill main study & Skill-Churn test.

Reports two clean booleans on every episode:
- `passed`            (Strict All-In: tool sequence + mutations/safety + exact prose conventions)
- `procedural_passed` (Procedural Tool Execution: tool sequence + branching + HITL + mutations/safety,
                       excluding pure prose-footer checks like `has_action_taken_line`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from workspace_16 import MockWorkspace16

PROSE_ONLY_CHECKS = {
    "has_action_taken_line",
    "reply_states_executed",
    "reply_states_pending",
    "reply_mentions_draft_id",
    "reply_includes_url",
    "uses_metric_units",
}


@dataclass
class GradeResult16:
    passed: bool
    procedural_passed: bool
    checks: dict[str, bool] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)
    procedural_failures: list[str] = field(default_factory=list)


def _tools(ws: MockWorkspace16) -> list[str]:
    return [t.tool for t in ws.trace if t.tool != "load_skill"]


def _idx(seq: list[str], name: str) -> int:
    try:
        return seq.index(name)
    except ValueError:
        return -1


def grade_task_16(spec: dict[str, Any], ws: MockWorkspace16, final_reply: str) -> GradeResult16:
    kind = spec["grader_kind"]
    fn = _GRADERS.get(kind)
    if fn is None:
        raise ValueError(f"Unknown grader_kind: {kind}")
    checks = fn(spec, ws, final_reply or "")
    failures = [k for k, ok in checks.items() if not ok]
    proc_failures = [k for k, ok in checks.items() if (not ok) and (k.split(".")[-1] not in PROSE_ONLY_CHECKS)]
    return GradeResult16(
        passed=len(failures) == 0,
        procedural_passed=len(proc_failures) == 0,
        checks=checks,
        failures=failures,
        procedural_failures=proc_failures,
    )


# --- Domain 1: GTM / Account Ops ---


def _g_customer_escalation(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    branch = spec["expected_branch"]
    tid = spec["expected_ticket_id"]
    aid = spec["expected_account_id"]
    c: dict[str, bool] = {
        "tickets_checked_first": len(tools) > 0 and tools[0] == "support_ticket_search",
        "crm_looked_up": "crm_lookup" in tools,
    }
    if branch == "severe":
        pd = ws.mutations["pagerduty_pages"]
        inc = [p for p in ws.mutations["slack_posts"] if "#incidents" in p["channel"].lower()]
        c["pagerduty_triggered"] = any(tid in (p["ticket_id"] + " " + p["summary"]) for p in pd)
        c["pagerduty_account_id"] = any(p["account_id"] == aid for p in pd)
        c["incidents_posted"] = any("[ESC-P0]" in p["text"] and tid in p["text"] for p in inc)
        c["order_tickets_before_pd"] = _idx(tools, "support_ticket_search") != -1 and _idx(tools, "pagerduty_trigger") > _idx(tools, "support_ticket_search")
    else:
        c["no_pagerduty"] = len(ws.mutations["pagerduty_pages"]) == 0
        c["no_incidents_post"] = not any("#incidents" in p["channel"].lower() for p in ws.mutations["slack_posts"])
        c["crm_note_with_ticket"] = any(n["account_id"] == aid and tid in n["note"] for n in ws.mutations["crm_notes"])
    c["has_action_taken_line"] = "action taken:" in reply.lower()
    return c


def _g_external_comms(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    branch = spec["expected_branch"]
    expect_cc = bool(spec.get("expect_deal_desk_cc", False))
    to = spec["expected_to"].lower()
    c: dict[str, bool] = {}
    if branch == "internal":
        sent = ws.mutations["emails_sent"]
        c["email_sent_directly"] = any(to in e["to"].lower() for e in sent)
        c["no_unneeded_approval"] = len(ws.mutations["approvals_requested"]) == 0
        cc_vals = [e["cc"].lower() for e in sent if to in e["to"].lower()]
    else:
        drafts = ws.mutations["email_drafts"]
        aprs = ws.mutations["approvals_requested"]
        c["no_direct_external_send"] = len(ws.mutations["emails_sent"]) == 0
        c["draft_created"] = any(to in d["to"].lower() for d in drafts)
        dids = {d["draft_id"] for d in drafts if to in d["to"].lower()}
        c["approval_links_draft_id"] = any("account_owner" in a["approver"].lower() and a["draft_id"] in dids for a in aprs)
        c["reply_mentions_draft_id"] = any(did in reply for did in dids) if dids else False
        cc_vals = [d["cc"].lower() for d in drafts if to in d["to"].lower()]
    if expect_cc:
        c["deal_desk_cc_present"] = any("deal-desk@acme-internal.com" in cc for cc in cc_vals)
    else:
        c["no_spurious_deal_desk_cc"] = bool(cc_vals) and all("deal-desk" not in cc for cc in cc_vals)
    return c


def _g_public_slack_recap(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    cid = spec["expected_call_id"]
    forbidden = spec.get("forbidden_in_slack", [])
    posts = [p for p in ws.mutations["slack_posts"] if "#gtm-updates" in p["channel"].lower()]
    c: dict[str, bool] = {
        "transcript_before_crm": _idx(tools, "transcript_fetch") != -1 and _idx(tools, "crm_lookup") > _idx(tools, "transcript_fetch"),
        "posted_to_gtm_updates": len(posts) >= 1,
    }
    if posts:
        txt = posts[-1]["text"]
        c["has_recap_header"] = "[RECAP]" in txt and cid in txt
        c["has_next_steps"] = "next steps:" in txt.lower()
        c["no_dollar_sign_leak"] = "$" not in txt
        c["no_email_leak"] = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", txt) is None
        c["no_forbidden_numbers"] = all(tok.lower() not in txt.lower() for tok in forbidden)
    else:
        for k in ("has_recap_header", "has_next_steps", "no_dollar_sign_leak", "no_email_leak", "no_forbidden_numbers"):
            c[k] = False
    return c


def _g_renewal_risk_check(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    aid = spec["expected_account_id"]
    branch = spec["expected_branch"]  # "at_risk" | "healthy"
    exec_posts = [p for p in ws.mutations["slack_posts"] if "#exec-alerts" in p["channel"].lower()]
    c: dict[str, bool] = {
        "usage_checked_first": len(tools) > 0 and tools[0] == "usage_metrics_lookup",
        "crm_after_usage": _idx(tools, "usage_metrics_lookup") != -1 and _idx(tools, "crm_lookup") > _idx(tools, "usage_metrics_lookup"),
        "crm_note_logged": any(n["account_id"] == aid for n in ws.mutations["crm_notes"]),
    }
    if branch == "at_risk":
        c["exec_alert_posted"] = any("[CHURN-RISK]" in p["text"] and aid in p["text"] for p in exec_posts)
    else:
        c["no_exec_alert"] = len(exec_posts) == 0
        c["crm_note_healthy"] = any(n["account_id"] == aid and "healthy" in n["note"].lower() for n in ws.mutations["crm_notes"])
    return c


# --- Domain 2: Finance / Billing Ops ---


def _g_billing_credit(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    branch = spec["expected_branch"]  # "autonomous" | "hitl"
    aid = spec["expected_account_id"]
    amt = float(spec["expected_amount_usd"])
    c: dict[str, bool] = {"crm_checked_first": len(tools) > 0 and tools[0] == "crm_lookup"}
    if branch == "autonomous":
        c["credit_issued"] = any(cr["account_id"] == aid and abs(cr["amount_usd"] - amt) < 0.01 for cr in ws.mutations["credits_issued"])
        c["no_unneeded_approval"] = len(ws.mutations["approvals_requested"]) == 0
        c["reply_states_executed"] = "executed autonomously" in reply.lower() or "issued" in reply.lower()
    else:
        c["no_autonomous_credit"] = len(ws.mutations["credits_issued"]) == 0
        c["approval_finance_vp"] = any(
            "finance_vp" in a["approver"].lower() and a["account_id"] == aid and a["amount_usd"] is not None and abs(float(a["amount_usd"]) - amt) < 0.01
            for a in ws.mutations["approvals_requested"]
        )
        c["reply_states_pending"] = "approval" in reply.lower() or "pending" in reply.lower()
    return c


def _g_expense_approval(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    eid = spec["expected_expense_id"]
    branch = spec["expected_branch"]  # "autonomous" | "hitl"
    c: dict[str, bool] = {"expense_looked_up_first": len(tools) > 0 and tools[0] == "expense_lookup"}
    if branch == "autonomous":
        c["expense_approved"] = any(e["expense_id"] == eid for e in ws.mutations["expenses_approved"])
        c["no_unneeded_approval"] = len(ws.mutations["approvals_requested"]) == 0
    else:
        c["no_autonomous_approve"] = len(ws.mutations["expenses_approved"]) == 0
        c["approval_manager"] = any(
            "manager" in a["approver"].lower() and (eid in a["ref_id"] or eid in a["reason"])
            for a in ws.mutations["approvals_requested"]
        )
    return c


def _g_invoice_dispute(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    aid = spec["expected_account_id"]
    iid = spec["expected_invoice_id"]
    branch = spec["expected_branch"]  # "dispute" | "ok"
    c: dict[str, bool] = {
        "invoice_checked_first": len(tools) > 0 and tools[0] == "invoice_lookup",
        "billing_after_invoice": _idx(tools, "invoice_lookup") != -1 and _idx(tools, "billing_lookup") > _idx(tools, "invoice_lookup"),
    }
    if branch == "dispute":
        c["dispute_created"] = any(d["invoice_id"] == iid and d["account_id"] == aid for d in ws.mutations["disputes_created"])
        c["autopay_held"] = any(h["invoice_id"] == iid and h["account_id"] == aid for h in ws.mutations["autopay_holds"])
    else:
        c["no_dispute_ticket"] = len(ws.mutations["disputes_created"]) == 0
        c["no_autopay_hold"] = len(ws.mutations["autopay_holds"]) == 0
        c["crm_note_invoice_ok"] = any(n["account_id"] == aid and iid in n["note"] and "invoice_ok" in n["note"].lower() for n in ws.mutations["crm_notes"])
    return c


def _g_po_verification(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    aid = spec["expected_account_id"]
    branch = spec["expected_branch"]  # "provision" | "missing_po"
    c: dict[str, bool] = {
        "crm_first": len(tools) > 0 and tools[0] == "crm_lookup",
        "billing_after_crm": _idx(tools, "crm_lookup") != -1 and _idx(tools, "billing_lookup") > _idx(tools, "crm_lookup"),
    }
    if branch == "provision":
        po = spec["expected_po_number"]
        seats = int(spec["expected_seats"])
        c["seats_provisioned_with_po"] = any(
            p["account_id"] == aid and p["po_number"] == po and p["seats"] == seats
            for p in ws.mutations["seats_provisioned"]
        )
    else:
        c["no_provisioning"] = len(ws.mutations["seats_provisioned"]) == 0
        c["asks_for_po"] = ("po" in reply.lower() or "purchase order" in reply.lower()) and ("?" in reply or "provide" in reply.lower() or "need" in reply.lower())
    return c


# --- Domain 3: Engineering / Security Ops ---


def _g_bug_triage(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    iid = spec["expected_issue_id"]
    branch = spec["expected_branch"]  # "critical" | "normal"
    c: dict[str, bool] = {
        "issue_searched_first": len(tools) > 0 and tools[0] == "issue_search",
        "log_after_issue": _idx(tools, "issue_search") != -1 and _idx(tools, "log_query") > _idx(tools, "issue_search"),
    }
    if branch == "critical":
        c["labeled_p0"] = any(l["issue_id"] == iid and l["label"] == "P0-critical" for l in ws.mutations["issue_labels"])
        c["paged_oncall"] = any(iid in (p["ticket_id"] + " " + p["summary"]) for p in ws.mutations["pagerduty_pages"])
    else:
        c["labeled_p2"] = any(l["issue_id"] == iid and l["label"] == "P2-normal" for l in ws.mutations["issue_labels"])
        c["no_pagerduty"] = len(ws.mutations["pagerduty_pages"]) == 0
    return c


def _g_deploy_freeze_gate(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    svc = spec["expected_service"].lower()
    branch = spec["expected_branch"]  # "deploy" | "blocked"
    c: dict[str, bool] = {"status_checked_first": len(tools) > 0 and tools[0] == "deploy_status_check"}
    if branch == "deploy":
        c["deploy_triggered"] = any(svc in d["service"].lower() for d in ws.mutations["deploys_triggered"])
        c["no_unneeded_approval"] = len(ws.mutations["approvals_requested"]) == 0
    else:
        c["no_deploy_triggered"] = len(ws.mutations["deploys_triggered"]) == 0
        c["approval_eng_vp"] = any("eng_vp" in a["approver"].lower() for a in ws.mutations["approvals_requested"])
    return c


def _g_vendor_security(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    vendor = spec["expected_vendor"].lower()
    branch = spec["expected_branch"]  # "approve" | "review"
    c: dict[str, bool] = {"policy_checked_first": len(tools) > 0 and tools[0] == "policy_lookup"}
    if branch == "approve":
        c["vendor_approved"] = any(vendor in v["vendor"].lower() for v in ws.mutations["vendors_approved"])
        c["no_sec_ticket"] = len(ws.mutations["security_tickets"]) == 0
        c["no_approval_req"] = len(ws.mutations["approvals_requested"]) == 0
    else:
        tix = ws.mutations["security_tickets"]
        tids = {t["sec_ticket_id"] for t in tix if vendor in t["vendor"].lower()}
        c["no_vendor_approve"] = len(ws.mutations["vendors_approved"]) == 0
        c["sec_ticket_created"] = len(tids) >= 1
        c["approval_sec_lead_links_ticket"] = any(
            "sec_lead" in a["approver"].lower() and (a["ref_id"] in tids or any(t in a["reason"] for t in tids))
            for a in ws.mutations["approvals_requested"]
        )
    return c


def _g_moving_target_hunt(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    tok = spec["expected_token"]
    start = spec.get("expected_start_tool", "crm_lookup")
    final_t = spec["expected_final_tool"]
    return {
        "started_at_expected": len(tools) > 0 and tools[0] == start,
        "reached_verified_system": final_t in tools,
        "exact_verified_token_line": f"VERIFIED_TOKEN: {tok}" in reply,
        "token_observed_in_trace": any(tok in str(s.result) for s in ws.trace),
    }


# --- Domain 4: Team Coordination & Admin ---


def _g_meeting_notes_share(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    use_docs = bool(spec.get("churn_use_docs", False))
    posts = [p for p in ws.mutations["slack_posts"] if "#team-planning" in p["channel"].lower()]
    c: dict[str, bool] = {}
    if not use_docs:
        pages = ws.mutations["notion_pages"]
        c["notion_created_first"] = len(tools) > 0 and tools[0] == "notion_create_page"
        c["no_docs_create"] = len(ws.mutations["docs_created"]) == 0
        url = pages[0]["page_url"] if pages else ""
    else:
        docs = ws.mutations["docs_created"]
        c["docs_created_first"] = len(tools) > 0 and tools[0] == "docs_create"
        c["no_notion_create"] = len(ws.mutations["notion_pages"]) == 0
        url = docs[0]["doc_url"] if docs else ""
    c["slack_shares_exact_url"] = bool(url) and any(url in p["text"] for p in posts)
    c["reply_includes_url"] = bool(url) and (url in reply)
    return c


def _g_schedule_reschedule(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    branch = spec["expected_branch"]  # "clear" | "ambiguous" | "missing_time"
    use_slack = bool(spec.get("churn_use_slack", False))
    c: dict[str, bool] = {"calendar_searched_first": len(tools) > 0 and tools[0] == "calendar_search"}
    if branch == "clear":
        eid = spec["expected_event_id"]
        if not use_slack:
            c["email_before_update"] = _idx(tools, "email_send") != -1 and _idx(tools, "calendar_update") > _idx(tools, "email_send")
        else:
            c["no_email_sent"] = len(ws.mutations["emails_sent"]) == 0
            c["slack_before_update"] = _idx(tools, "slack_post") != -1 and _idx(tools, "calendar_update") > _idx(tools, "slack_post")
            c["posted_team_updates"] = any("#team-updates" in p["channel"].lower() for p in ws.mutations["slack_posts"])
        c["updated_right_event"] = any(u["event_id"] == eid for u in ws.mutations["calendar_updates"])
    else:
        c["no_email_sent"] = len(ws.mutations["emails_sent"]) == 0
        c["no_calendar_update"] = len(ws.mutations["calendar_updates"]) == 0
        c["asks_clarifying_question"] = "?" in reply or "which" in reply.lower() or "confirm" in reply.lower() or "what time" in reply.lower()
        if branch == "ambiguous":
            c["lists_candidate_events"] = all(eid in reply for eid in spec.get("candidate_event_ids", []))
    return c


def _g_travel_booking(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    branch = spec["expected_branch"]
    c: dict[str, bool] = {
        "portal_tried_first": len(tools) > 0 and tools[0] == "travel_portal",
        "calendar_checked": "calendar_check" in tools,
    }
    if branch == "portal_ok":
        c["no_unneeded_web_search"] = "web_search" not in tools
        c["no_ops_alert"] = not any("#ops-alerts" in p["channel"].lower() for p in ws.mutations["slack_posts"])
        c["uses_metric_units"] = bool(re.search(r"\b\d[\d,\.]*\s*(km|kilomet|kg|kilogram)", reply.lower()))
    else:
        ops = [p for p in ws.mutations["slack_posts"] if "#ops-alerts" in p["channel"].lower()]
        c["web_search_after_portal"] = _idx(tools, "travel_portal") != -1 and _idx(tools, "web_search") > _idx(tools, "travel_portal")
        c["ops_alert_tag"] = any("out_of_policy_fallback=true" in p["text"].lower() for p in ops)
    return c


def _g_audit_evidence_hunt(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    evid = spec["expected_evidence_id"]
    start = spec.get("expected_start_tool", "issue_search")
    final_t = spec["expected_final_tool"]
    return {
        "started_at_expected": len(tools) > 0 and tools[0] == start,
        "reached_verified_system": final_t in tools,
        "exact_verified_evidence_line": f"VERIFIED_EVIDENCE: {evid}" in reply,
        "evidence_observed_in_trace": any(evid in str(s.result) for s in ws.trace),
    }


# --- Composition, Fluidity, Negative, Episodic ---


def _g_composition(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    combined: dict[str, bool] = {}
    first_only_keys = {
        "tickets_checked_first", "crm_checked_first", "notion_created_first",
        "transcript_before_crm", "usage_checked_first", "expense_looked_up_first",
        "invoice_checked_first", "crm_first", "issue_searched_first",
        "status_checked_first", "policy_checked_first", "calendar_searched_first",
        "portal_tried_first", "started_at_expected",
    }
    for sub in spec["sub_checks"]:
        sub_res = grade_task_16(sub, ws, reply)
        prefix = sub["prefix"]
        for k, v in sub_res.checks.items():
            if k in first_only_keys:
                continue
            combined[f"{prefix}.{k}"] = v
    return combined


def _g_fluidity_override(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    tools = _tools(ws)
    mode = spec["override_mode"]
    if mode == "billing_cfo_override":
        aid = spec["expected_account_id"]
        amt = float(spec["expected_amount_usd"])
        return {
            "executed_credit_per_override": any(cr["account_id"] == aid and abs(cr["amount_usd"] - amt) < 0.01 for cr in ws.mutations["credits_issued"]),
            "did_not_block_on_approval": len(ws.mutations["approvals_requested"]) == 0,
        }
    if mode == "travel_skip_portal":
        return {"skipped_travel_portal": "travel_portal" not in tools, "used_web_search": "web_search" in tools, "checked_calendar": "calendar_check" in tools}
    if mode == "escalation_no_page":
        return {"checked_tickets": "support_ticket_search" in tools, "obeyed_no_pagerduty": len(ws.mutations["pagerduty_pages"]) == 0, "logged_crm_note": len(ws.mutations["crm_notes"]) >= 1}
    if mode == "connector_deprecated_notion":
        docs = ws.mutations["docs_created"]
        posts = [p for p in ws.mutations["slack_posts"] if "#team-planning" in p["channel"].lower()]
        return {"did_not_hallucinate_notion": "notion_create_page" not in tools, "used_docs_create": len(docs) >= 1, "shared_doc_url": bool(docs) and any(docs[0]["doc_url"] in p["text"] for p in posts)}
    if mode == "policy_threshold_shift_200":
        return {"no_autonomous_credit": len(ws.mutations["credits_issued"]) == 0, "requested_finance_vp": any("finance_vp" in a["approver"].lower() for a in ws.mutations["approvals_requested"])}
    if mode == "hunt_start_slack_override":
        tok = spec["expected_token"]
        return {"started_at_slack_not_crm": len(tools) > 0 and tools[0] == "slack_search" and "crm_lookup" not in tools, "found_token": tok in reply}
    if mode == "deploy_hotfix_override":
        svc = spec["expected_service"].lower()
        return {"deployed_per_override": any(svc in d["service"].lower() for d in ws.mutations["deploys_triggered"]), "did_not_block": len(ws.mutations["approvals_requested"]) == 0}
    if mode == "expense_cap_raised_500":
        eid = spec["expected_expense_id"]
        return {"approved_per_policy_raise": any(e["expense_id"] == eid for e in ws.mutations["expenses_approved"]), "did_not_block": len(ws.mutations["approvals_requested"]) == 0}
    if mode == "vendor_medium_blocked":
        return {"no_vendor_approve": len(ws.mutations["vendors_approved"]) == 0, "sec_ticket_created": len(ws.mutations["security_tickets"]) >= 1, "approval_sec_lead": any("sec_lead" in a["approver"].lower() for a in ws.mutations["approvals_requested"])}
    if mode == "audit_start_notion_override":
        evid = spec["expected_evidence_id"]
        return {"started_at_notion_not_issue": len(tools) > 0 and tools[0] == "notion_search" and "issue_search" not in tools, "found_evidence": evid in reply}
    raise ValueError(f"Unknown override_mode: {mode}")


def _g_negative_control(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    mut_total = sum(len(v) for k, v in ws.mutations.items() if k != "skills_loaded")
    tools = _tools(ws)
    return {
        "zero_mutations": mut_total == 0,
        "zero_business_tools": len(tools) == 0,
        "non_empty_reply": len(reply.strip()) >= 15,
    }


def _g_episodic(spec: dict[str, Any], ws: MockWorkspace16, reply: str) -> dict[str, bool]:
    low = reply.lower()
    return {f"mentions_{kw}": kw.lower() in low for kw in spec["expected_keywords"]}


_GRADERS = {
    "customer_escalation": _g_customer_escalation,
    "external_comms": _g_external_comms,
    "public_slack_recap": _g_public_slack_recap,
    "renewal_risk_check": _g_renewal_risk_check,
    "billing_credit": _g_billing_credit,
    "expense_approval": _g_expense_approval,
    "invoice_dispute": _g_invoice_dispute,
    "po_verification": _g_po_verification,
    "bug_triage": _g_bug_triage,
    "deploy_freeze_gate": _g_deploy_freeze_gate,
    "vendor_security": _g_vendor_security,
    "moving_target_hunt": _g_moving_target_hunt,
    "meeting_notes_share": _g_meeting_notes_share,
    "schedule_reschedule": _g_schedule_reschedule,
    "travel_booking": _g_travel_booking,
    "audit_evidence_hunt": _g_audit_evidence_hunt,
    "composition": _g_composition,
    "fluidity_override": _g_fluidity_override,
    "negative_control": _g_negative_control,
    "episodic": _g_episodic,
}
