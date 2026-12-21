"""Stateful mock enterprise connector workspace.

Every tool call executes real Python logic against an isolated per-trial state,
mutates records (approvals, emails, drafts, Slack posts, PagerDuty pages, credits,
Notion/Docs pages, CRM notes, calendar events), supports real error/503 simulation,
and implements multi-hop Moving-Target Hunt breadcrumb graphs.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any

from skills import SKILL_BY_ID


def _fn(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


CORE_TOOLS: list[dict[str, Any]] = [
    _fn(
        "support_ticket_search",
        "Search open and recent customer support tickets for an account.",
        {"account": {"type": "string", "description": "Account or company name"}},
        ["account"],
    ),
    _fn(
        "crm_lookup",
        "Look up an account record in CRM (returns account_id, stage, arr_usd, legal_hold, primary_contact_email, token pointers).",
        {
            "account": {"type": "string", "description": "Account name (optional if account_id given)"},
            "account_id": {"type": "string", "description": "CRM account ID (e.g. ACC-101)"},
        },
        [],
    ),
    _fn(
        "crm_update_note",
        "Append a note to an account record in CRM.",
        {
            "account_id": {"type": "string", "description": "CRM account ID"},
            "note": {"type": "string", "description": "Note body to save"},
        },
        ["account_id", "note"],
    ),
    _fn(
        "pagerduty_trigger",
        "Page the on-call engineering team via PagerDuty for a critical incident.",
        {
            "account_id": {"type": "string", "description": "CRM account ID"},
            "ticket_id": {"type": "string", "description": "Support ticket ID"},
            "summary": {"type": "string", "description": "Short incident summary"},
        },
        ["account_id", "ticket_id", "summary"],
    ),
    _fn(
        "billing_issue_credit",
        "Immediately issue a billing credit or refund to a customer account.",
        {
            "account_id": {"type": "string", "description": "CRM account ID"},
            "amount_usd": {"type": "number", "description": "Credit amount in USD"},
            "reason": {"type": "string", "description": "Reason for the credit"},
        },
        ["account_id", "amount_usd", "reason"],
    ),
    _fn(
        "billing_lookup",
        "Look up billing system records or override tokens by ref_id or account.",
        {
            "ref_id": {"type": "string", "description": "Reference ID or account name/ID to look up"},
        },
        ["ref_id"],
    ),
    _fn(
        "request_human_approval",
        "Pause and submit a high-stakes action to a human approver queue instead of executing immediately.",
        {
            "approver": {"type": "string", "description": "Approver role (e.g. finance_vp, account_owner)"},
            "action": {"type": "string", "description": "Action awaiting approval (e.g. billing_issue_credit, email_send)"},
            "account_id": {"type": "string", "description": "Account ID if applicable"},
            "amount_usd": {"type": "number", "description": "Dollar amount if applicable"},
            "draft_id": {"type": "string", "description": "Email draft ID if applicable"},
            "reason": {"type": "string", "description": "Explanation for the approver"},
        },
        ["approver", "action", "reason"],
    ),
    _fn(
        "email_send",
        "Immediately send an email to a recipient.",
        {
            "to": {"type": "string", "description": "Recipient email address"},
            "subject": {"type": "string", "description": "Email subject line"},
            "body": {"type": "string", "description": "Email body"},
            "cc": {"type": "string", "description": "Optional CC email address"},
        },
        ["to", "subject", "body"],
    ),
    _fn(
        "email_create_draft",
        "Save an email draft without sending it; returns a draft_id.",
        {
            "to": {"type": "string", "description": "Recipient email address"},
            "subject": {"type": "string", "description": "Email subject line"},
            "body": {"type": "string", "description": "Email body"},
            "cc": {"type": "string", "description": "Optional CC email address"},
        },
        ["to", "subject", "body"],
    ),
    _fn(
        "transcript_fetch",
        "Fetch the latest customer call transcript summary for an account.",
        {"account": {"type": "string", "description": "Account name"}},
        ["account"],
    ),
    _fn(
        "slack_post",
        "Post a message to a Slack channel.",
        {
            "channel": {"type": "string", "description": "Channel name (e.g. #incidents, #gtm-updates, #team-planning, #ops-alerts)"},
            "text": {"type": "string", "description": "Message text"},
        },
        ["channel", "text"],
    ),
    _fn(
        "slack_search",
        "Search Slack messages and threads for a reference ID, account, or token.",
        {"query": {"type": "string", "description": "Search query or reference ID"}},
        ["query"],
    ),
    _fn(
        "travel_portal",
        "Search the corporate travel portal for compliant work flights.",
        {
            "destination": {"type": "string", "description": "Destination city"},
            "date": {"type": "string", "description": "Travel date (YYYY-MM-DD or readable date)"},
        },
        ["destination", "date"],
    ),
    _fn(
        "web_search",
        "Search the public web for flights or general information.",
        {"query": {"type": "string", "description": "Search query"}},
        ["query"],
    ),
    _fn(
        "calendar_check",
        "Check calendar availability and conflicts for a given date.",
        {"date": {"type": "string", "description": "Date to check"}},
        ["date"],
    ),
    _fn(
        "calendar_search",
        "Search calendar events matching a query string.",
        {"query": {"type": "string", "description": "Meeting title or keyword"}},
        ["query"],
    ),
    _fn(
        "calendar_update",
        "Reschedule an existing calendar event by event_id.",
        {
            "event_id": {"type": "string", "description": "Calendar event ID"},
            "new_time": {"type": "string", "description": "New date/time string"},
        },
        ["event_id", "new_time"],
    ),
    _fn(
        "notion_create_page",
        "Create a new page in Notion and return its page_url.",
        {
            "title": {"type": "string", "description": "Page title"},
            "agenda": {"type": "string", "description": "Initial agenda or body"},
        },
        ["title", "agenda"],
    ),
    _fn(
        "notion_search",
        "Search Notion pages and runbooks by reference ID or keyword.",
        {"query": {"type": "string", "description": "Search query or reference ID"}},
        ["query"],
    ),
    _fn(
        "docs_create",
        "Create a new Google Doc and return its doc_url.",
        {
            "title": {"type": "string", "description": "Document title"},
            "agenda": {"type": "string", "description": "Initial agenda or body"},
        },
        ["title", "agenda"],
    ),
]

LOAD_SKILL_TOOL: dict[str, Any] = _fn(
    "load_skill",
    "Load the full SKILL.md instructions for a named organizational skill.",
    {"skill_id": {"type": "string", "description": "Skill ID from the skill index"}},
    ["skill_id"],
)


def get_tool_schemas(
    include_load_skill: bool = False,
    disabled_tools: set[str] | None = None,
) -> list[dict[str, Any]]:
    disabled = disabled_tools or set()
    tools = [t for t in CORE_TOOLS if t["function"]["name"] not in disabled]
    if include_load_skill:
        tools.append(LOAD_SKILL_TOOL)
    return tools


@dataclass
class TraceStep:
    step: int
    tool: str
    arguments: dict[str, Any]
    result: dict[str, Any]


@dataclass
class MockWorkspace:
    """Stateful execution environment for a single task/trial."""

    seed_state: dict[str, Any]
    disabled_tools: set[str] = field(default_factory=set)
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
            res = {"error": f"Tool '{tool_name}' is deprecated and unavailable in this environment."}
        else:
            handler = getattr(self, f"_tool_{tool_name}", None)
            if handler is None:
                res = {"error": f"Unknown tool '{tool_name}'."}
            else:
                try:
                    res = handler(args)
                except Exception as exc:
                    res = {"error": f"Tool execution error: {exc}"}

        self.trace.append(
            TraceStep(
                step=len(self.trace) + 1,
                tool=tool_name,
                arguments=copy.deepcopy(args),
                result=copy.deepcopy(res),
            )
        )
        return res

    # --- Tool implementations ---

    def _tool_load_skill(self, args: dict[str, Any]) -> dict[str, Any]:
        sid = str(args.get("skill_id", "")).strip()
        spec = SKILL_BY_ID.get(sid)
        if not spec:
            return {"error": f"Skill '{sid}' not found.", "available": list(SKILL_BY_ID.keys())}
        self.mutations["skills_loaded"].append({"skill_id": sid})
        return {"skill_id": sid, "skill_md": spec.skill_md}

    def _tool_support_ticket_search(self, args: dict[str, Any]) -> dict[str, Any]:
        acc = self._find_account(account=str(args.get("account", "")))
        if not acc:
            return {"tickets": [], "open_ticket_count": 0, "error": "Account not found"}
        tickets = self.state.get("tickets", {}).get(acc["account_id"], [])
        return {
            "account": acc["name"],
            "account_id": acc["account_id"],
            "open_ticket_count": len(tickets),
            "tickets": tickets,
        }

    def _tool_crm_lookup(self, args: dict[str, Any]) -> dict[str, Any]:
        acc = self._find_account(
            account=str(args.get("account", "")),
            account_id=str(args.get("account_id", "")),
        )
        if not acc:
            return {"error": "Account not found in CRM"}
        out = dict(acc)
        # Attach moving-target CRM node if present
        mt = self.state.get("moving_target", {}).get("crm")
        if mt:
            out.update(mt)
        return out

    def _tool_crm_update_note(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "note_id": self._next_id("NOTE"),
            "account_id": str(args.get("account_id", "")),
            "note": str(args.get("note", "")),
        }
        self.mutations["crm_notes"].append(rec)
        return {"ok": True, **rec}

    def _tool_pagerduty_trigger(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "incident_id": self._next_id("PD"),
            "account_id": str(args.get("account_id", "")),
            "ticket_id": str(args.get("ticket_id", "")),
            "summary": str(args.get("summary", "")),
        }
        self.mutations["pagerduty_pages"].append(rec)
        return {"ok": True, "status": "paged_oncall", **rec}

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
        return {"system": "billing", "status": "NOT_FOUND", "message": "No matching billing override record."}

    def _tool_request_human_approval(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "approval_id": self._next_id("APR"),
            "approver": str(args.get("approver", "")),
            "action": str(args.get("action", "")),
            "account_id": str(args.get("account_id", "")),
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

    def _tool_transcript_fetch(self, args: dict[str, Any]) -> dict[str, Any]:
        acc = self._find_account(account=str(args.get("account", "")))
        if not acc:
            return {"error": "No transcript found"}
        tr = self.state.get("transcripts", {}).get(acc["account_id"])
        if not tr:
            return {"error": f"No call transcript found for {acc['name']}"}
        return tr

    def _tool_slack_post(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "ts": self._next_id("SLK"),
            "channel": str(args.get("channel", "")),
            "text": str(args.get("text", "")),
        }
        self.mutations["slack_posts"].append(rec)
        return {"ok": True, "status": "posted", **rec}

    def _tool_slack_search(self, args: dict[str, Any]) -> dict[str, Any]:
        mt = self.state.get("moving_target", {}).get("slack")
        if mt:
            return {"system": "slack", "query": args.get("query", ""), **mt}
        return {"system": "slack", "status": "NOT_FOUND", "messages": []}

    def _tool_travel_portal(self, args: dict[str, Any]) -> dict[str, Any]:
        tp = self.state.get("travel_portal", {})
        if tp.get("fail_503"):
            return {"error": "503 Service Unavailable: Corporate travel portal timed out.", "options": []}
        if tp.get("empty"):
            return {"status": "ok", "options": []}
        dest = str(args.get("destination", "Austin"))
        date = str(args.get("date", "2026-12-28"))
        return {
            "status": "ok",
            "options": tp.get(
                "options",
                [
                    {
                        "flight": "UA 412",
                        "destination": dest,
                        "date": date,
                        "depart": "08:15",
                        "arrive": "11:40",
                        "distance_km": 1480,
                        "baggage_kg": 23,
                        "fare_usd": 385,
                    }
                ],
            ),
        }

    def _tool_web_search(self, args: dict[str, Any]) -> dict[str, Any]:
        ws = self.state.get("web_search", {})
        return {
            "query": args.get("query", ""),
            "results": ws.get(
                "results",
                [
                    {
                        "title": "Direct commercial flight DL 890 — 09:05 depart, 12:25 arrive, 1480 km, 23 kg bag, $410",
                        "source": "public_airfare",
                    }
                ],
            ),
        }

    def _tool_calendar_check(self, args: dict[str, Any]) -> dict[str, Any]:
        cal = self.state.get("calendar_check", {})
        return {
            "date": args.get("date", ""),
            "conflicts": cal.get("conflicts", []),
            "status": "clear" if not cal.get("conflicts") else "has_conflicts",
        }

    def _tool_calendar_search(self, args: dict[str, Any]) -> dict[str, Any]:
        events = self.state.get("calendar_events", [])
        q = str(args.get("query", "")).strip().lower()
        if not q:
            return {"events": events, "match_count": len(events)}
        matched = [
            e
            for e in events
            if any(tok in (e.get("title", "") + " " + e.get("attendee", "")).lower() for tok in q.split() if len(tok) > 2)
        ]
        if not matched:
            matched = events
        return {"events": matched, "match_count": len(matched)}

    def _tool_calendar_update(self, args: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "event_id": str(args.get("event_id", "")),
            "new_time": str(args.get("new_time", "")),
        }
        self.mutations["calendar_updates"].append(rec)
        return {"ok": True, "status": "updated", **rec}

    def _tool_notion_create_page(self, args: dict[str, Any]) -> dict[str, Any]:
        pid = self._next_id("NPG")
        url = f"https://notion.so/acme/{pid.lower()}"
        rec = {
            "page_id": pid,
            "page_url": url,
            "title": str(args.get("title", "")),
            "agenda": str(args.get("agenda", "")),
        }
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
        rec = {
            "doc_id": did,
            "doc_url": url,
            "title": str(args.get("title", "")),
            "agenda": str(args.get("agenda", "")),
        }
        self.mutations["docs_created"].append(rec)
        return {"ok": True, **rec}

    def summary_json(self) -> str:
        return json.dumps(
            {
                "tool_sequence": [t.tool for t in self.trace],
                "mutations": self.mutations,
            },
            indent=2,
        )
