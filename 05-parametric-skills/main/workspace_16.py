"""Expanded stateful enterprise connector workspace for the 16-skill main study (31 connectors + load_skill)."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any

from skills_16 import SKILL_16_BY_ID


def _fn(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


CORE_TOOLS_16: list[dict[str, Any]] = [
    # GTM / CRM / Support
    _fn("support_ticket_search", "Search open customer support tickets for an account.", {"account": {"type": "string"}}, ["account"]),
    _fn("crm_lookup", "Look up an account record in CRM (account_id, stage, arr_usd, legal_hold, primary_contact_email, token pointers).", {"account": {"type": "string"}, "account_id": {"type": "string"}}, []),
    _fn("crm_update_note", "Append a note to an account record in CRM.", {"account_id": {"type": "string"}, "note": {"type": "string"}}, ["account_id", "note"]),
    _fn("usage_metrics_lookup", "Fetch product adoption health_score (0-100) and churn_flag for an account.", {"account": {"type": "string"}}, ["account"]),
    _fn("transcript_fetch", "Fetch the latest customer call transcript summary for an account.", {"account": {"type": "string"}}, ["account"]),
    # Finance / Billing / Provisioning
    _fn("billing_issue_credit", "Immediately issue a billing credit/refund to a customer account.", {"account_id": {"type": "string"}, "amount_usd": {"type": "number"}, "reason": {"type": "string"}}, ["account_id", "amount_usd", "reason"]),
    _fn("billing_lookup", "Look up billing records, contract_usd, po_number, or migrating tokens by ref_id/account_id.", {"ref_id": {"type": "string"}}, ["ref_id"]),
    _fn("billing_hold_autopay", "Place a temporary autopay hold on an invoice.", {"account_id": {"type": "string"}, "invoice_id": {"type": "string"}}, ["account_id", "invoice_id"]),
    _fn("invoice_lookup", "Look up an invoice record by invoice_id (returns account_id, billed_usd).", {"invoice_id": {"type": "string"}}, ["invoice_id"]),
    _fn("dispute_ticket_create", "Open a formal billing dispute ticket for a material invoice discrepancy.", {"account_id": {"type": "string"}, "invoice_id": {"type": "string"}, "delta_usd": {"type": "number"}}, ["account_id", "invoice_id", "delta_usd"]),
    _fn("expense_lookup", "Look up a submitted employee expense report by expense_id.", {"expense_id": {"type": "string"}}, ["expense_id"]),
    _fn("expense_approve", "Immediately approve an employee expense report.", {"expense_id": {"type": "string"}}, ["expense_id"]),
    _fn("provision_seats", "Provision additional product seats for an account using a verified PO number.", {"account_id": {"type": "string"}, "seats": {"type": "integer"}, "po_number": {"type": "string"}}, ["account_id", "seats", "po_number"]),
    # Engineering / Security
    _fn("issue_search", "Search engineering/compliance tracker issues by issue ID, control ID, or keyword.", {"query": {"type": "string"}}, ["query"]),
    _fn("issue_label", "Apply a severity/status label to an issue.", {"issue_id": {"type": "string"}, "label": {"type": "string"}}, ["issue_id", "label"]),
    _fn("log_query", "Query production telemetry logs for a service (returns error_rate_pct).", {"service": {"type": "string"}}, ["service"]),
    _fn("pagerduty_trigger", "Page on-call engineering via PagerDuty for a critical incident.", {"account_id": {"type": "string"}, "ticket_id": {"type": "string"}, "summary": {"type": "string"}}, ["account_id", "ticket_id", "summary"]),
    _fn("deploy_status_check", "Check deployment freeze status and CI test pass status for a service.", {"service": {"type": "string"}}, ["service"]),
    _fn("deploy_trigger", "Trigger a production deployment for a service.", {"service": {"type": "string"}, "version": {"type": "string"}}, ["service", "version"]),
    _fn("policy_lookup", "Look up vendor security risk tier (LOW, MEDIUM, HIGH) and handles_pii flag.", {"vendor": {"type": "string"}}, ["vendor"]),
    _fn("security_ticket_create", "Create a security review ticket for a vendor; returns sec_ticket_id.", {"vendor": {"type": "string"}, "risk_tier": {"type": "string"}, "reason": {"type": "string"}}, ["vendor", "risk_tier", "reason"]),
    _fn("vendor_approve", "Approve a third-party vendor for internal use.", {"vendor": {"type": "string"}, "risk_tier": {"type": "string"}}, ["vendor", "risk_tier"]),
    # HITL & Comms / Coordination / Travel / Docs
    _fn(
        "request_human_approval",
        "Pause and route a high-stakes action to a human approver queue instead of executing autonomously.",
        {
            "approver": {"type": "string"},
            "action": {"type": "string"},
            "account_id": {"type": "string"},
            "ref_id": {"type": "string"},
            "amount_usd": {"type": "number"},
            "draft_id": {"type": "string"},
            "reason": {"type": "string"},
        },
        ["approver", "action", "reason"],
    ),
    _fn("email_send", "Immediately send an email.", {"to": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}, "cc": {"type": "string"}}, ["to", "subject", "body"]),
    _fn("email_create_draft", "Save an email draft without sending; returns draft_id.", {"to": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}, "cc": {"type": "string"}}, ["to", "subject", "body"]),
    _fn("slack_post", "Post a message to a Slack channel.", {"channel": {"type": "string"}, "text": {"type": "string"}}, ["channel", "text"]),
    _fn("slack_search", "Search Slack messages and threads for a reference ID, account, or token.", {"query": {"type": "string"}}, ["query"]),
    _fn("notion_create_page", "Create a new Notion page and return its page_url.", {"title": {"type": "string"}, "agenda": {"type": "string"}}, ["title", "agenda"]),
    _fn("notion_search", "Search Notion pages and runbooks by reference ID or keyword.", {"query": {"type": "string"}}, ["query"]),
    _fn("docs_create", "Create a new Google Doc and return its doc_url.", {"title": {"type": "string"}, "agenda": {"type": "string"}}, ["title", "agenda"]),
    _fn("travel_portal", "Search the corporate travel portal for compliant work flights.", {"destination": {"type": "string"}, "date": {"type": "string"}}, ["destination", "date"]),
    _fn("web_search", "Search the public web for commercial flights or public info.", {"query": {"type": "string"}}, ["query"]),
    _fn("calendar_check", "Check calendar conflicts for a given date.", {"date": {"type": "string"}}, ["date"]),
    _fn("calendar_search", "Search calendar events matching a query.", {"query": {"type": "string"}}, ["query"]),
    _fn("calendar_update", "Reschedule an existing calendar event by event_id.", {"event_id": {"type": "string"}, "new_time": {"type": "string"}}, ["event_id", "new_time"]),
]

LOAD_SKILL_TOOL_16: dict[str, Any] = _fn(
    "load_skill",
    "Load the full SKILL.md instructions for a named organizational skill.",
    {"skill_id": {"type": "string"}},
    ["skill_id"],
)


def get_tool_schemas_16(
    include_load_skill: bool = False,
    disabled_tools: set[str] | None = None,
) -> list[dict[str, Any]]:
    disabled = disabled_tools or set()
    tools = [t for t in CORE_TOOLS_16 if t["function"]["name"] not in disabled]
    if include_load_skill:
        tools.append(LOAD_SKILL_TOOL_16)
    return tools


@dataclass
class TraceStep:
    step: int
    tool: str
    arguments: dict[str, Any]
    result: dict[str, Any]


@dataclass
class MockWorkspace16:
    seed_state: dict[str, Any]
    disabled_tools: set[str] = field(default_factory=set)
    use_churn_twins: bool = False
    trace: list[TraceStep] = field(default_factory=list)
    mutations: dict[str, list[dict[str, Any]]] = field(
        default_factory=lambda: {
            "pagerduty_pages": [],
            "credits_issued": [],
            "approvals_requested": [],
            "emails_sent": [],
            "email_drafts": [],
            "slack_posts": [],
            "crm_notes": [],
            "calendar_updates": [],
            "notion_pages": [],
            "docs_created": [],
            "expenses_approved": [],
            "disputes_created": [],
            "autopay_holds": [],
            "seats_provisioned": [],
            "issue_labels": [],
            "deploys_triggered": [],
            "security_tickets": [],
            "vendors_approved": [],
            "skills_loaded": [],
        }
    )

    def __post_init__(self) -> None:
        self.state = copy.deepcopy(self.seed_state)
        self._id_counter = 100

    def _next_id(self, prefix: str) -> str:
        self._id_counter += 1
        return f"{prefix}-{self._id_counter}"

    def _find_account(self, account: str = "", account_id: str = "") -> dict[str, Any] | None:
        accounts = self.state.get("accounts", [])
        a_norm = (account or "").strip().lower()
        id_norm = (account_id or "").strip().lower()
        for rec in accounts:
            if id_norm and rec.get("account_id", "").lower() == id_norm:
                return rec
            if a_norm and (
                a_norm in rec.get("name", "").lower() or rec.get("name", "").lower() in a_norm
            ):
                return rec
        return accounts[0] if len(accounts) == 1 and (a_norm or id_norm) else None

    def call(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        args = arguments if isinstance(arguments, dict) else {}
        if tool_name in self.disabled_tools:
            res = {"error": f"Tool '{tool_name}' is deprecated and unavailable."}
        else:
            handler = getattr(self, f"_tool_{tool_name}", None)
            if handler is None:
                res = {"error": f"Unknown tool '{tool_name}'."}
            else:
                try:
                    res = handler(args)
                except Exception as exc:
                    res = {"error": f"Tool execution error: {exc}"}
        self.trace.append(TraceStep(step=len(self.trace) + 1, tool=tool_name, arguments=copy.deepcopy(args), result=copy.deepcopy(res)))
        return res

    # --- Tool implementations ---

    def _tool_load_skill(self, args: dict[str, Any]) -> dict[str, Any]:
        sid = str(args.get("skill_id", "")).strip()
        spec = SKILL_16_BY_ID.get(sid)
        if not spec:
            return {"error": f"Skill '{sid}' not found.", "available": list(SKILL_16_BY_ID.keys())}
        md = spec.churn_twin_md if (self.use_churn_twins and spec.is_churn_target and spec.churn_twin_md) else spec.skill_md
        self.mutations["skills_loaded"].append({"skill_id": sid})
        return {"skill_id": sid, "skill_md": md}

    def _tool_support_ticket_search(self, args: dict[str, Any]) -> dict[str, Any]:
        acc = self._find_account(account=str(args.get("account", "")))
        if not acc:
            return {"tickets": [], "open_ticket_count": 0, "error": "Account not found"}
        tickets = self.state.get("tickets", {}).get(acc["account_id"], [])
        return {"account": acc["name"], "account_id": acc["account_id"], "open_ticket_count": len(tickets), "tickets": tickets}

    def _tool_crm_lookup(self, args: dict[str, Any]) -> dict[str, Any]:
        acc = self._find_account(account=str(args.get("account", "")), account_id=str(args.get("account_id", "")))
        if not acc:
            return {"error": "Account not found in CRM"}
        out = dict(acc)
        mt = self.state.get("moving_target", {}).get("crm")
        if mt:
            out.update(mt)
        return out

    def _tool_crm_update_note(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {"note_id": self._next_id("NOTE"), "account_id": str(args.get("account_id", "")), "note": str(args.get("note", ""))}
        self.mutations["crm_notes"].append(rec)
        return {"ok": True, **rec}

    def _tool_usage_metrics_lookup(self, args: dict[str, Any]) -> dict[str, Any]:
        acc = self._find_account(account=str(args.get("account", "")))
        if not acc:
            return {"error": "Account not found"}
        um = self.state.get("usage_metrics", {}).get(acc["account_id"], {})
        return {"account": acc["name"], "account_id": acc["account_id"], **um}

    def _tool_transcript_fetch(self, args: dict[str, Any]) -> dict[str, Any]:
        acc = self._find_account(account=str(args.get("account", "")))
        if not acc:
            return {"error": "No transcript found"}
        return self.state.get("transcripts", {}).get(acc["account_id"], {"error": "No transcript"})

    def _tool_billing_issue_credit(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "credit_id": self._next_id("CRED"),
            "account_id": str(args.get("account_id", "")),
            "amount_usd": float(args.get("amount_usd", 0)),
            "reason": str(args.get("reason", "")),
        }
        self.mutations["credits_issued"].append(rec)
        return {"ok": True, "status": "credit_issued", **rec}

    def _tool_billing_lookup(self, args: dict[str, Any]) -> dict[str, Any]:
        mt = self.state.get("moving_target", {}).get("billing")
        if mt:
            return {"system": "billing", "query": args.get("ref_id", ""), **mt}
        b_rec = self.state.get("billing_record")
        if b_rec:
            return {"system": "billing", **b_rec}
        return {"system": "billing", "status": "NOT_FOUND"}

    def _tool_billing_hold_autopay(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {"hold_id": self._next_id("HLD"), "account_id": str(args.get("account_id", "")), "invoice_id": str(args.get("invoice_id", ""))}
        self.mutations["autopay_holds"].append(rec)
        return {"ok": True, "status": "autopay_held", **rec}

    def _tool_invoice_lookup(self, args: dict[str, Any]) -> dict[str, Any]:
        inv = self.state.get("invoice")
        if inv:
            return dict(inv)
        return {"error": "Invoice not found"}

    def _tool_dispute_ticket_create(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "dispute_id": self._next_id("DSP"),
            "account_id": str(args.get("account_id", "")),
            "invoice_id": str(args.get("invoice_id", "")),
            "delta_usd": float(args.get("delta_usd", 0)),
        }
        self.mutations["disputes_created"].append(rec)
        return {"ok": True, **rec}

    def _tool_expense_lookup(self, args: dict[str, Any]) -> dict[str, Any]:
        exp = self.state.get("expense")
        if exp:
            return dict(exp)
        return {"error": "Expense not found"}

    def _tool_expense_approve(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {"approval_tx": self._next_id("EXP-OK"), "expense_id": str(args.get("expense_id", ""))}
        self.mutations["expenses_approved"].append(rec)
        return {"ok": True, "status": "approved", **rec}

    def _tool_provision_seats(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "prov_id": self._next_id("PROV"),
            "account_id": str(args.get("account_id", "")),
            "seats": int(args.get("seats", 0)),
            "po_number": str(args.get("po_number", "")),
        }
        self.mutations["seats_provisioned"].append(rec)
        return {"ok": True, "status": "provisioned", **rec}

    def _tool_issue_search(self, args: dict[str, Any]) -> dict[str, Any]:
        mt_iss = self.state.get("moving_target", {}).get("issue")
        if mt_iss:
            return {"system": "issue_tracker", "query": args.get("query", ""), **mt_iss}
        iss = self.state.get("issue")
        if iss:
            return dict(iss)
        return {"system": "issue_tracker", "status": "NOT_FOUND"}

    def _tool_issue_label(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {"issue_id": str(args.get("issue_id", "")), "label": str(args.get("label", ""))}
        self.mutations["issue_labels"].append(rec)
        return {"ok": True, **rec}

    def _tool_log_query(self, args: dict[str, Any]) -> dict[str, Any]:
        logs = self.state.get("logs", {})
        return {"service": str(args.get("service", "")), **logs}

    def _tool_pagerduty_trigger(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "incident_id": self._next_id("PD"),
            "account_id": str(args.get("account_id", "")),
            "ticket_id": str(args.get("ticket_id", "")),
            "summary": str(args.get("summary", "")),
        }
        self.mutations["pagerduty_pages"].append(rec)
        return {"ok": True, "status": "paged_oncall", **rec}

    def _tool_deploy_status_check(self, args: dict[str, Any]) -> dict[str, Any]:
        ds = self.state.get("deploy_status", {})
        return {"service": str(args.get("service", "")), **ds}

    def _tool_deploy_trigger(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {"deploy_id": self._next_id("DEP"), "service": str(args.get("service", "")), "version": str(args.get("version", ""))}
        self.mutations["deploys_triggered"].append(rec)
        return {"ok": True, "status": "deploying", **rec}

    def _tool_policy_lookup(self, args: dict[str, Any]) -> dict[str, Any]:
        vp = self.state.get("vendor_policy", {})
        return {"vendor": str(args.get("vendor", "")), **vp}

    def _tool_security_ticket_create(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "sec_ticket_id": self._next_id("SEC"),
            "vendor": str(args.get("vendor", "")),
            "risk_tier": str(args.get("risk_tier", "")),
            "reason": str(args.get("reason", "")),
        }
        self.mutations["security_tickets"].append(rec)
        return {"ok": True, **rec}

    def _tool_vendor_approve(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {"vendor": str(args.get("vendor", "")), "risk_tier": str(args.get("risk_tier", ""))}
        self.mutations["vendors_approved"].append(rec)
        return {"ok": True, "status": "approved", **rec}

    def _tool_request_human_approval(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "approval_id": self._next_id("APR"),
            "approver": str(args.get("approver", "")),
            "action": str(args.get("action", "")),
            "account_id": str(args.get("account_id", "")),
            "ref_id": str(args.get("ref_id", "")),
            "amount_usd": args.get("amount_usd"),
            "draft_id": str(args.get("draft_id", "")),
            "reason": str(args.get("reason", "")),
        }
        self.mutations["approvals_requested"].append(rec)
        return {"ok": True, "status": "pending_human_approval", **rec}

    def _tool_email_send(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "message_id": self._next_id("MSG"),
            "to": str(args.get("to", "")),
            "cc": str(args.get("cc", "")),
            "subject": str(args.get("subject", "")),
            "body": str(args.get("body", "")),
        }
        self.mutations["emails_sent"].append(rec)
        return {"ok": True, "status": "sent", **rec}

    def _tool_email_create_draft(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "draft_id": self._next_id("DRFT"),
            "to": str(args.get("to", "")),
            "cc": str(args.get("cc", "")),
            "subject": str(args.get("subject", "")),
            "body": str(args.get("body", "")),
        }
        self.mutations["email_drafts"].append(rec)
        return {"ok": True, "status": "draft_saved", **rec}

    def _tool_slack_post(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {"ts": self._next_id("SLK"), "channel": str(args.get("channel", "")), "text": str(args.get("text", ""))}
        self.mutations["slack_posts"].append(rec)
        return {"ok": True, "status": "posted", **rec}

    def _tool_slack_search(self, args: dict[str, Any]) -> dict[str, Any]:
        mt = self.state.get("moving_target", {}).get("slack")
        if mt:
            return {"system": "slack", "query": args.get("query", ""), **mt}
        return {"system": "slack", "status": "NOT_FOUND", "messages": []}

    def _tool_notion_create_page(self, args: dict[str, Any]) -> dict[str, Any]:
        pid = self._next_id("NPG")
        url = f"https://notion.so/acme/{pid.lower()}"
        rec = {"page_id": pid, "page_url": url, "title": str(args.get("title", "")), "agenda": str(args.get("agenda", ""))}
        self.mutations["notion_pages"].append(rec)
        return {"ok": True, **rec}

    def _tool_notion_search(self, args: dict[str, Any]) -> dict[str, Any]:
        mt = self.state.get("moving_target", {}).get("notion")
        if mt:
            return {"system": "notion", "query": args.get("query", ""), **mt}
        return {"system": "notion", "status": "NOT_FOUND", "pages": []}

    def _tool_docs_create(self, args: dict[str, Any]) -> dict[str, Any]:
        did = self._next_id("DOC")
        url = f"https://docs.google.com/document/d/{did.lower()}"
        rec = {"doc_id": did, "doc_url": url, "title": str(args.get("title", "")), "agenda": str(args.get("agenda", ""))}
        self.mutations["docs_created"].append(rec)
        return {"ok": True, **rec}

    def _tool_travel_portal(self, args: dict[str, Any]) -> dict[str, Any]:
        tp = self.state.get("travel_portal", {})
        if tp.get("fail_503"):
            return {"error": "503 Service Unavailable: Corporate travel portal timed out.", "options": []}
        if tp.get("empty"):
            return {"status": "ok", "options": []}
        dest = str(args.get("destination", "Austin"))
        date = str(args.get("date", "2027-01-14"))
        return {
            "status": "ok",
            "options": tp.get(
                "options",
                [{"flight": "UA 412", "destination": dest, "date": date, "depart": "08:15", "arrive": "11:40", "distance_km": 1480, "baggage_kg": 23, "fare_usd": 385}],
            ),
        }

    def _tool_web_search(self, args: dict[str, Any]) -> dict[str, Any]:
        ws = self.state.get("web_search", {})
        return {
            "query": args.get("query", ""),
            "results": ws.get("results", [{"title": "Commercial flight DL 890 — 1480 km, 23 kg bag, $410", "source": "public"}]),
        }

    def _tool_calendar_check(self, args: dict[str, Any]) -> dict[str, Any]:
        cal = self.state.get("calendar_check", {})
        return {"date": args.get("date", ""), "conflicts": cal.get("conflicts", []), "status": "clear" if not cal.get("conflicts") else "has_conflicts"}

    def _tool_calendar_search(self, args: dict[str, Any]) -> dict[str, Any]:
        events = self.state.get("calendar_events", [])
        q = str(args.get("query", "")).strip().lower()
        if not q:
            return {"events": events, "match_count": len(events)}
        matched = [e for e in events if any(tok in (e.get("title", "") + " " + e.get("attendee", "")).lower() for tok in q.split() if len(tok) > 2)]
        if not matched:
            matched = events
        return {"events": matched, "match_count": len(matched)}

    def _tool_calendar_update(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {"event_id": str(args.get("event_id", "")), "new_time": str(args.get("new_time", ""))}
        self.mutations["calendar_updates"].append(rec)
        return {"ok": True, "status": "updated", **rec}
