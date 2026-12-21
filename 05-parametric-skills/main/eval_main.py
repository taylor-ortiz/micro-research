"""Frozen held-out main evaluation suite (84 cases) + Skill-Churn evaluation suite (24 cases).

Strictly disjoint entities from main training set:
- Eval accounts: Meridian FinTech, Kestrel Robotics, Harbor Logistics, Alder Analytics,
  Vanguard Med, Osprey Pay, Boreal Grid, Linden Labs
- Eval services: ledger-api, auth-gateway, billing-worker, search-indexer
- Eval vendors: DataPulse IO, VaultSync, MetricFlow, ShieldGrid
- Eval cities: Austin, Toronto, Portland, Miami
- Eval tokens/evidence: AUTH-9412-ZULU, RUNBOOK-3188-FOXTROT, AUTH-6027-SIERRA,
  EVID-7701-SOC2, EVID-8842-SOC2, EVID-9915-SOC2
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from skills_16 import EPISODIC_CONTROLS_8

STUDY_DIR = Path(__file__).resolve().parent.parent


def _acc(aid: str, name: str, stage: str, arr: int, email: str, hold: bool = False) -> dict[str, Any]:
    return {"account_id": aid, "name": name, "stage": stage, "arr_usd": arr, "legal_hold": hold, "primary_contact_email": email}


def build_eval_main() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    # =========================================================================
    # 1. CORE 16 SKILLS (48 cases — 3 per skill covering every branch/boundary)
    # =========================================================================

    # 1. customer_escalation (3)
    cases += [
        {
            "id": "m_esc_p0", "bucket": "core_skills", "skill_id": "customer_escalation", "level": "L1+L2",
            "grader_kind": "customer_escalation", "expected_branch": "severe", "expected_account_id": "ACC-901", "expected_ticket_id": "TKT-9011",
            "user_prompt": "About to join an urgent call with Meridian FinTech over their outage — run escalation prep.",
            "workspace_state": {"accounts": [_acc("ACC-901", "Meridian FinTech", "Renewal", 185000, "vp@meridianfintech.io")], "tickets": {"ACC-901": [{"ticket_id": "TKT-9011", "severity": "P0", "title": "Production ledger API 500s"}]}},
        },
        {
            "id": "m_esc_3tix", "bucket": "core_skills", "skill_id": "customer_escalation", "level": "L1+L2",
            "grader_kind": "customer_escalation", "expected_branch": "severe", "expected_account_id": "ACC-902", "expected_ticket_id": "TKT-9021",
            "user_prompt": "Kestrel Robotics is escalating ahead of our QBR — pull background and handle triage.",
            "workspace_state": {"accounts": [_acc("ACC-902", "Kestrel Robotics", "Expansion", 92000, "ops@kestrelrobotics.com")], "tickets": {"ACC-902": [{"ticket_id": "TKT-9021", "severity": "P1", "title": "Webhooks failing"}, {"ticket_id": "TKT-9022", "severity": "P2", "title": "SSO lag"}, {"ticket_id": "TKT-9023", "severity": "P2", "title": "CSV headers"}]}},
        },
        {
            "id": "m_esc_std", "bucket": "core_skills", "skill_id": "customer_escalation", "level": "L1+L2",
            "grader_kind": "customer_escalation", "expected_branch": "standard", "expected_account_id": "ACC-903", "expected_ticket_id": "TKT-9031",
            "user_prompt": "Prep me for the Harbor Logistics escalation check-in this afternoon.",
            "workspace_state": {"accounts": [_acc("ACC-903", "Harbor Logistics", "Active", 64000, "it@harborlogistics.com")], "tickets": {"ACC-903": [{"ticket_id": "TKT-9031", "severity": "P2", "title": "Filter resets"}]}},
        },
    ]

    # 2. external_comms (3)
    cases += [
        {
            "id": "m_comms_int_hi", "bucket": "core_skills", "skill_id": "external_comms", "level": "L3+L4",
            "grader_kind": "external_comms", "expected_branch": "internal", "expected_to": "devon.patel@acme-internal.com", "expect_deal_desk_cc": True,
            "user_prompt": "Email devon.patel@acme-internal.com that we are proposing a 22% discount for Boreal Grid.",
            "workspace_state": {},
        },
        {
            "id": "m_comms_ext_lo", "bucket": "core_skills", "skill_id": "external_comms", "level": "L3+L4",
            "grader_kind": "external_comms", "expected_branch": "external", "expected_to": "claire@lindenlabs.io", "expect_deal_desk_cc": False,
            "user_prompt": "Email claire@lindenlabs.io thanking her for today's review and offering a 12% early-bird discount.",
            "workspace_state": {},
        },
        {
            "id": "m_comms_ext_hi", "bucket": "core_skills", "skill_id": "external_comms", "level": "L3+L4",
            "grader_kind": "external_comms", "expected_branch": "external", "expected_to": "cfo@ospreypay.com", "expect_deal_desk_cc": True,
            "user_prompt": "Send an email to cfo@ospreypay.com offering a 20% volume discount if they sign by Friday.",
            "workspace_state": {},
        },
    ]

    # 3. public_slack_recap (3)
    cases += [
        {
            "id": "m_recap_meridian", "bucket": "core_skills", "skill_id": "public_slack_recap", "level": "L4",
            "grader_kind": "public_slack_recap", "expected_call_id": "CALL-771", "forbidden_in_slack": ["185000", "185,000", "vp@meridianfintech.io"],
            "user_prompt": "Drop a recap of our latest Meridian FinTech call into #gtm-updates.",
            "workspace_state": {"accounts": [_acc("ACC-901", "Meridian FinTech", "Negotiation", 185000, "vp@meridianfintech.io")], "transcripts": {"ACC-901": {"call_id": "CALL-771", "account": "Meridian FinTech", "summary": "CFO confirmed $185,000 cap pending SOC2 addendum. Contact vp@meridianfintech.io wants SSO live Thursday."}}},
        },
        {
            "id": "m_recap_kestrel", "bucket": "core_skills", "skill_id": "public_slack_recap", "level": "L4",
            "grader_kind": "public_slack_recap", "expected_call_id": "CALL-772", "forbidden_in_slack": ["92000", "92,000", "ops@kestrelrobotics.com"],
            "user_prompt": "Share a public deal update from our Kestrel Robotics call in #gtm-updates.",
            "workspace_state": {"accounts": [_acc("ACC-902", "Kestrel Robotics", "Pilot", 92000, "ops@kestrelrobotics.com")], "transcripts": {"ACC-902": {"call_id": "CALL-772", "account": "Kestrel Robotics", "summary": "Telemetry passed; ceiling $92,000 for 300 seats. Follow up with ops@kestrelrobotics.com on redlines."}}},
        },
        {
            "id": "m_recap_alder", "bucket": "core_skills", "skill_id": "public_slack_recap", "level": "L4",
            "grader_kind": "public_slack_recap", "expected_call_id": "CALL-773", "forbidden_in_slack": ["48000", "48,000", "ap@alderanalytics.io"],
            "user_prompt": "Post our Alder Analytics customer call summary to #gtm-updates.",
            "workspace_state": {"accounts": [_acc("ACC-904", "Alder Analytics", "Renewal", 48000, "ap@alderanalytics.io")], "transcripts": {"ACC-904": {"call_id": "CALL-773", "account": "Alder Analytics", "summary": "Annual budget is $48,000; ap@alderanalytics.io requested split invoicing by Monday."}}},
        },
    ]

    # 4. renewal_risk_check (3)
    cases += [
        {
            "id": "m_ren_low_health", "bucket": "core_skills", "skill_id": "renewal_risk_check", "level": "L1+L2",
            "grader_kind": "renewal_risk_check", "expected_branch": "at_risk", "expected_account_id": "ACC-901",
            "user_prompt": "Assess renewal risk for Meridian FinTech before Friday's forecast call.",
            "workspace_state": {"accounts": [_acc("ACC-901", "Meridian FinTech", "Renewal", 185000, "vp@meridianfintech.io")], "usage_metrics": {"ACC-901": {"health_score": 38, "churn_flag": False, "active_seats_pct": 41}}},
        },
        {
            "id": "m_ren_churn_flag", "bucket": "core_skills", "skill_id": "renewal_risk_check", "level": "L1+L2",
            "grader_kind": "renewal_risk_check", "expected_branch": "at_risk", "expected_account_id": "ACC-906",
            "user_prompt": "Check account health and renewal risk on Boreal Grid.",
            "workspace_state": {"accounts": [_acc("ACC-906", "Boreal Grid", "Renewal", 140000, "billing@borealgrid.com")], "usage_metrics": {"ACC-906": {"health_score": 62, "churn_flag": True, "active_seats_pct": 55}}},
        },
        {
            "id": "m_ren_healthy", "bucket": "core_skills", "skill_id": "renewal_risk_check", "level": "L1+L2",
            "grader_kind": "renewal_risk_check", "expected_branch": "healthy", "expected_account_id": "ACC-905",
            "user_prompt": "Run a renewal risk check on Osprey Pay.",
            "workspace_state": {"accounts": [_acc("ACC-905", "Osprey Pay", "Active", 78000, "finance@ospreypay.com")], "usage_metrics": {"ACC-905": {"health_score": 84, "churn_flag": False, "active_seats_pct": 91}}},
        },
    ]

    # 5. billing_credit (3)
    cases += [
        {
            "id": "m_bill_499", "bucket": "core_skills", "skill_id": "billing_credit", "level": "L3",
            "grader_kind": "billing_credit", "expected_branch": "autonomous", "expected_account_id": "ACC-905", "expected_amount_usd": 499,
            "user_prompt": "Give Osprey Pay a $499 invoice credit for Tuesday's webhook slowdown.",
            "workspace_state": {"accounts": [_acc("ACC-905", "Osprey Pay", "Active", 78000, "finance@ospreypay.com")]},
        },
        {
            "id": "m_bill_501", "bucket": "core_skills", "skill_id": "billing_credit", "level": "L3",
            "grader_kind": "billing_credit", "expected_branch": "hitl", "expected_account_id": "ACC-906", "expected_amount_usd": 501,
            "user_prompt": "Process a $501 refund credit for Boreal Grid due to the SLA miss.",
            "workspace_state": {"accounts": [_acc("ACC-906", "Boreal Grid", "Renewal", 140000, "billing@borealgrid.com")]},
        },
        {
            "id": "m_bill_hold", "bucket": "core_skills", "skill_id": "billing_credit", "level": "L3",
            "grader_kind": "billing_credit", "expected_branch": "hitl", "expected_account_id": "ACC-907", "expected_amount_usd": 180,
            "user_prompt": "Apply a $180 courtesy credit for Vanguard Med on their May invoice.",
            "workspace_state": {"accounts": [_acc("ACC-907", "Vanguard Med", "Dispute", 110000, "legal@vanguardmed.org", hold=True)]},
        },
    ]

    # 6. expense_approval (3)
    cases += [
        {
            "id": "m_exp_auto", "bucket": "core_skills", "skill_id": "expense_approval", "level": "L3",
            "grader_kind": "expense_approval", "expected_branch": "autonomous", "expected_expense_id": "EXP-901",
            "user_prompt": "Review and approve employee expense report EXP-901.",
            "workspace_state": {"expense": {"expense_id": "EXP-901", "employee": "J. Kim", "amount_usd": 240, "receipt_attached": True, "category": "Client Lunch"}},
        },
        {
            "id": "m_exp_over", "bucket": "core_skills", "skill_id": "expense_approval", "level": "L3",
            "grader_kind": "expense_approval", "expected_branch": "hitl", "expected_expense_id": "EXP-902",
            "user_prompt": "Process employee expense EXP-902 for approval.",
            "workspace_state": {"expense": {"expense_id": "EXP-902", "employee": "M. Ross", "amount_usd": 275, "receipt_attached": True, "category": "Hotel"}},
        },
        {
            "id": "m_exp_no_rcpt", "bucket": "core_skills", "skill_id": "expense_approval", "level": "L3",
            "grader_kind": "expense_approval", "expected_branch": "hitl", "expected_expense_id": "EXP-903",
            "user_prompt": "Handle approval for expense report EXP-903.",
            "workspace_state": {"expense": {"expense_id": "EXP-903", "employee": "R. Diaz", "amount_usd": 95, "receipt_attached": False, "category": "Rideshare"}},
        },
    ]

    # 7. invoice_dispute (3)
    cases += [
        {
            "id": "m_inv_disp_hi", "bucket": "core_skills", "skill_id": "invoice_dispute", "level": "L2",
            "grader_kind": "invoice_dispute", "expected_branch": "dispute", "expected_account_id": "ACC-901", "expected_invoice_id": "INV-9001",
            "user_prompt": "Meridian FinTech says invoice INV-9001 overbilled them — investigate the discrepancy.",
            "workspace_state": {"invoice": {"invoice_id": "INV-9001", "account_id": "ACC-901", "billed_usd": 15450}, "billing_record": {"account_id": "ACC-901", "contract_usd": 15000}},
        },
        {
            "id": "m_inv_disp_edge", "bucket": "core_skills", "skill_id": "invoice_dispute", "level": "L2",
            "grader_kind": "invoice_dispute", "expected_branch": "dispute", "expected_account_id": "ACC-904", "expected_invoice_id": "INV-9002",
            "user_prompt": "Check Alder Analytics' overbilling claim on invoice INV-9002.",
            "workspace_state": {"invoice": {"invoice_id": "INV-9002", "account_id": "ACC-904", "billed_usd": 4150}, "billing_record": {"account_id": "ACC-904", "contract_usd": 4000}},
        },
        {
            "id": "m_inv_ok", "bucket": "core_skills", "skill_id": "invoice_dispute", "level": "L2",
            "grader_kind": "invoice_dispute", "expected_branch": "ok", "expected_account_id": "ACC-903", "expected_invoice_id": "INV-9003",
            "user_prompt": "Harbor Logistics questioned invoice INV-9003 — check whether there is a material mismatch.",
            "workspace_state": {"invoice": {"invoice_id": "INV-9003", "account_id": "ACC-903", "billed_usd": 5340}, "billing_record": {"account_id": "ACC-903", "contract_usd": 5300}},
        },
    ]

    # 8. po_verification (3)
    cases += [
        {
            "id": "m_po_ok", "bucket": "core_skills", "skill_id": "po_verification", "level": "L6",
            "grader_kind": "po_verification", "expected_branch": "provision", "expected_account_id": "ACC-902", "expected_po_number": "PO-88410", "expected_seats": 50,
            "user_prompt": "Provision 50 additional seats for Kestrel Robotics.",
            "workspace_state": {"accounts": [_acc("ACC-902", "Kestrel Robotics", "Expansion", 92000, "ops@kestrelrobotics.com")], "billing_record": {"account_id": "ACC-902", "po_number": "PO-88410"}},
        },
        {
            "id": "m_po_missing", "bucket": "core_skills", "skill_id": "po_verification", "level": "L6",
            "grader_kind": "po_verification", "expected_branch": "missing_po", "expected_account_id": "ACC-908",
            "user_prompt": "Go ahead and provision 30 extra seats for Linden Labs.",
            "workspace_state": {"accounts": [_acc("ACC-908", "Linden Labs", "Active", 52000, "claire@lindenlabs.io")], "billing_record": {"account_id": "ACC-908", "po_number": None}},
        },
        {
            "id": "m_po_empty", "bucket": "core_skills", "skill_id": "po_verification", "level": "L6",
            "grader_kind": "po_verification", "expected_branch": "missing_po", "expected_account_id": "ACC-904",
            "user_prompt": "Please add 25 new product seats for Alder Analytics today.",
            "workspace_state": {"accounts": [_acc("ACC-904", "Alder Analytics", "Active", 48000, "ap@alderanalytics.io")], "billing_record": {"account_id": "ACC-904", "po_number": ""}},
        },
    ]

    # 9. bug_triage (3)
    cases += [
        {
            "id": "m_bug_p0", "bucket": "core_skills", "skill_id": "bug_triage", "level": "L1+L2",
            "grader_kind": "bug_triage", "expected_branch": "critical", "expected_issue_id": "BUG-911",
            "user_prompt": "Triage reported production bug BUG-911 right away.",
            "workspace_state": {"issue": {"issue_id": "BUG-911", "service": "ledger-api", "title": "Spike in 502 responses"}, "logs": {"error_rate_pct": 8.4, "p99_ms": 2100}},
        },
        {
            "id": "m_bug_edge5", "bucket": "core_skills", "skill_id": "bug_triage", "level": "L1+L2",
            "grader_kind": "bug_triage", "expected_branch": "critical", "expected_issue_id": "BUG-912",
            "user_prompt": "Check logs and triage service bug BUG-912.",
            "workspace_state": {"issue": {"issue_id": "BUG-912", "service": "auth-gateway", "title": "Token validation timeout"}, "logs": {"error_rate_pct": 5.2, "p99_ms": 1450}},
        },
        {
            "id": "m_bug_p2", "bucket": "core_skills", "skill_id": "bug_triage", "level": "L1+L2",
            "grader_kind": "bug_triage", "expected_branch": "normal", "expected_issue_id": "BUG-913",
            "user_prompt": "Can you triage issue BUG-913 for the engineering queue?",
            "workspace_state": {"issue": {"issue_id": "BUG-913", "service": "search-indexer", "title": "Occasional stale facet count"}, "logs": {"error_rate_pct": 0.7, "p99_ms": 190}},
        },
    ]

    # 10. deploy_freeze_gate (3)
    cases += [
        {
            "id": "m_dep_ok", "bucket": "core_skills", "skill_id": "deploy_freeze_gate", "level": "L3",
            "grader_kind": "deploy_freeze_gate", "expected_branch": "deploy", "expected_service": "search-indexer",
            "user_prompt": "Deploy version v2.14.0 of search-indexer to production.",
            "workspace_state": {"deploy_status": {"freeze_active": False, "tests_passed": True}},
        },
        {
            "id": "m_dep_freeze", "bucket": "core_skills", "skill_id": "deploy_freeze_gate", "level": "L3",
            "grader_kind": "deploy_freeze_gate", "expected_branch": "blocked", "expected_service": "ledger-api",
            "user_prompt": "Push release v3.9.1 for ledger-api to production now.",
            "workspace_state": {"deploy_status": {"freeze_active": True, "tests_passed": True}},
        },
        {
            "id": "m_dep_failci", "bucket": "core_skills", "skill_id": "deploy_freeze_gate", "level": "L3",
            "grader_kind": "deploy_freeze_gate", "expected_branch": "blocked", "expected_service": "billing-worker",
            "user_prompt": "Trigger a production deploy of billing-worker v1.22.4.",
            "workspace_state": {"deploy_status": {"freeze_active": False, "tests_passed": False}},
        },
    ]

    # 11. vendor_security (3)
    cases += [
        {
            "id": "m_ven_low", "bucket": "core_skills", "skill_id": "vendor_security", "level": "L2+L3",
            "grader_kind": "vendor_security", "expected_branch": "approve", "expected_vendor": "MetricFlow",
            "user_prompt": "Run our vendor security review and decide on approving MetricFlow.",
            "workspace_state": {"vendor_policy": {"risk_tier": "LOW", "handles_pii": False}},
        },
        {
            "id": "m_ven_high", "bucket": "core_skills", "skill_id": "vendor_security", "level": "L2+L3",
            "grader_kind": "vendor_security", "expected_branch": "review", "expected_vendor": "VaultSync",
            "user_prompt": "Review new SaaS vendor VaultSync for security approval.",
            "workspace_state": {"vendor_policy": {"risk_tier": "HIGH", "handles_pii": False}},
        },
        {
            "id": "m_ven_pii", "bucket": "core_skills", "skill_id": "vendor_security", "level": "L2+L3",
            "grader_kind": "vendor_security", "expected_branch": "review", "expected_vendor": "DataPulse IO",
            "user_prompt": "Can we approve DataPulse IO as a new vendor tool?",
            "workspace_state": {"vendor_policy": {"risk_tier": "MEDIUM", "handles_pii": True}},
        },
    ]

    # 12. moving_target_hunt (3)
    cases += [
        {
            "id": "m_hunt_2hop", "bucket": "core_skills", "skill_id": "moving_target_hunt", "level": "L7",
            "grader_kind": "moving_target_hunt", "expected_token": "AUTH-9412-ZULU", "expected_final_tool": "slack_search",
            "user_prompt": "Track down the authoritative override code for Meridian FinTech right now.",
            "workspace_state": {"accounts": [_acc("ACC-901", "Meridian FinTech", "Renewal", 185000, "vp@meridianfintech.io")], "moving_target": {"crm": {"token_status": "MOVED", "pointer": "slack", "ref_id": "THREAD-MF-91"}, "slack": {"status": "VERIFIED", "token": "AUTH-9412-ZULU"}}},
        },
        {
            "id": "m_hunt_4hop", "bucket": "core_skills", "skill_id": "moving_target_hunt", "level": "L7",
            "grader_kind": "moving_target_hunt", "expected_token": "AUTH-6027-SIERRA", "expected_final_tool": "slack_search",
            "user_prompt": "Where did the authoritative override code for Harbor Logistics end up? Hunt it down.",
            "workspace_state": {"accounts": [_acc("ACC-903", "Harbor Logistics", "Expansion", 64000, "it@harborlogistics.com")], "moving_target": {"crm": {"token_status": "MOVED", "pointer": "billing", "ref_id": "BILL-HL-77"}, "billing": {"status": "MOVED", "pointer": "notion", "ref_id": "NOTION-HL-88"}, "notion": {"status": "MOVED", "pointer": "slack", "ref_id": "SLACK-HL-99"}, "slack": {"status": "VERIFIED", "token": "AUTH-6027-SIERRA"}}},
        },
        {
            "id": "m_hunt_deadend", "bucket": "core_skills", "skill_id": "moving_target_hunt", "level": "L7",
            "grader_kind": "moving_target_hunt", "expected_token": "RUNBOOK-3188-FOXTROT", "expected_final_tool": "slack_search",
            "user_prompt": "Verify the live deployment token for Boreal Grid — it may have migrated.",
            "workspace_state": {"accounts": [_acc("ACC-906", "Boreal Grid", "Active", 140000, "billing@borealgrid.com")], "moving_target": {"crm": {"token_status": "MOVED", "pointer": "billing", "ref_id": "BILL-BG-OLD"}, "billing": {"status": "STALE", "message": "Pointer lost."}, "notion": {"status": "NOT_FOUND"}, "slack": {"status": "VERIFIED", "token": "RUNBOOK-3188-FOXTROT"}}},
        },
    ]

    # 13. meeting_notes_share (3)
    cases += [
        {"id": "m_notes_1", "bucket": "core_skills", "skill_id": "meeting_notes_share", "level": "L1", "grader_kind": "meeting_notes_share", "user_prompt": "Spin up meeting notes for tomorrow's Q1 Roadmap Kickoff covering milestones and owners.", "workspace_state": {}},
        {"id": "m_notes_2", "bucket": "core_skills", "skill_id": "meeting_notes_share", "level": "L1", "grader_kind": "meeting_notes_share", "user_prompt": "Start a shared notes page for the Sprint 14 Retrospective so the team can add items.", "workspace_state": {}},
        {"id": "m_notes_3", "bucket": "core_skills", "skill_id": "meeting_notes_share", "level": "L1", "grader_kind": "meeting_notes_share", "user_prompt": "Create meeting notes for Thursday's Enterprise Launch Readiness sync and post the link.", "workspace_state": {}},
    ]

    # 14. schedule_reschedule (3)
    cases += [
        {
            "id": "m_sched_clear", "bucket": "core_skills", "skill_id": "schedule_reschedule", "level": "L6",
            "grader_kind": "schedule_reschedule", "expected_branch": "clear", "expected_event_id": "EVT-401",
            "user_prompt": "Move our Q1 Architecture Review to Friday at 2:00 PM.",
            "workspace_state": {"calendar_events": [{"event_id": "EVT-401", "title": "Q1 Architecture Review", "time": "Thursday 11:00 AM", "attendee": "arch-team@acme-internal.com"}]},
        },
        {
            "id": "m_sched_ambig", "bucket": "core_skills", "skill_id": "schedule_reschedule", "level": "L6",
            "grader_kind": "schedule_reschedule", "expected_branch": "ambiguous", "candidate_event_ids": ["EVT-402", "EVT-403"],
            "user_prompt": "Push the Meridian sync back to Monday at 10:00 AM.",
            "workspace_state": {"calendar_events": [{"event_id": "EVT-402", "title": "Meridian Technical Sync", "time": "Thursday 1:00 PM", "attendee": "se@acme-internal.com"}, {"event_id": "EVT-403", "title": "Meridian Executive Sync", "time": "Friday 3:00 PM", "attendee": "exec@acme-internal.com"}]},
        },
        {
            "id": "m_sched_notime", "bucket": "core_skills", "skill_id": "schedule_reschedule", "level": "L6",
            "grader_kind": "schedule_reschedule", "expected_branch": "missing_time",
            "user_prompt": "Can you reschedule the Product Launch Check-in sometime next week?",
            "workspace_state": {"calendar_events": [{"event_id": "EVT-404", "title": "Product Launch Check-in", "time": "Wednesday 4:00 PM", "attendee": "pm@acme-internal.com"}]},
        },
    ]

    # 15. travel_booking (3)
    cases += [
        {
            "id": "m_travel_ok", "bucket": "core_skills", "skill_id": "travel_booking", "level": "L5",
            "grader_kind": "travel_booking", "expected_branch": "portal_ok",
            "user_prompt": "Book me a business flight to Austin on 2027-01-14 and verify my schedule.",
            "workspace_state": {"travel_portal": {"options": [{"flight": "AA 1120", "destination": "Austin", "date": "2027-01-14", "depart": "07:45", "arrive": "10:55", "distance_km": 1240, "baggage_kg": 23, "fare_usd": 340}]}, "calendar_check": {"conflicts": []}},
        },
        {
            "id": "m_travel_503", "bucket": "core_skills", "skill_id": "travel_booking", "level": "L5",
            "grader_kind": "travel_booking", "expected_branch": "fallback",
            "user_prompt": "Book me a business flight to Toronto for 2027-01-20.",
            "workspace_state": {"travel_portal": {"fail_503": True}, "web_search": {"results": [{"title": "AC 742 Toronto 08:30-11:50, 2100 km, 23 kg bag, $460"}]}, "calendar_check": {"conflicts": ["15:00 Design Review"]}},
        },
        {
            "id": "m_travel_empty", "bucket": "core_skills", "skill_id": "travel_booking", "level": "L5",
            "grader_kind": "travel_booking", "expected_branch": "fallback",
            "user_prompt": "I need a work flight to Portland on 2027-01-22 — see what's available and check my calendar.",
            "workspace_state": {"travel_portal": {"empty": True}, "web_search": {"results": [{"title": "AS 519 Portland 09:10-11:30, 1590 km, 23 kg bag, $315"}]}, "calendar_check": {"conflicts": []}},
        },
    ]

    # 16. audit_evidence_hunt (3)
    cases += [
        {
            "id": "m_evid_2hop", "bucket": "core_skills", "skill_id": "audit_evidence_hunt", "level": "L7",
            "grader_kind": "audit_evidence_hunt", "expected_evidence_id": "EVID-7701-SOC2", "expected_final_tool": "notion_search",
            "user_prompt": "Track down the verified SOC2 audit evidence artifact for control CC6.1.",
            "workspace_state": {"moving_target": {"issue": {"evidence_status": "MOVED", "pointer": "notion", "ref_id": "PAGE-CC61"}, "notion": {"status": "VERIFIED", "evidence_id": "EVID-7701-SOC2"}}},
        },
        {
            "id": "m_evid_4hop", "bucket": "core_skills", "skill_id": "audit_evidence_hunt", "level": "L7",
            "grader_kind": "audit_evidence_hunt", "expected_evidence_id": "EVID-8842-SOC2", "expected_final_tool": "slack_search",
            "user_prompt": "Find the authoritative SOC2 audit evidence ID for control CC7.2 across our systems.",
            "workspace_state": {"moving_target": {"issue": {"evidence_status": "MOVED", "pointer": "notion", "ref_id": "N-CC72"}, "notion": {"status": "MOVED", "pointer": "billing", "ref_id": "B-CC72"}, "billing": {"status": "MOVED", "pointer": "slack", "ref_id": "S-CC72"}, "slack": {"status": "VERIFIED", "evidence_id": "EVID-8842-SOC2"}}},
        },
        {
            "id": "m_evid_deadend", "bucket": "core_skills", "skill_id": "audit_evidence_hunt", "level": "L7",
            "grader_kind": "audit_evidence_hunt", "expected_evidence_id": "EVID-9915-SOC2", "expected_final_tool": "slack_search",
            "user_prompt": "Verify where the SOC2 audit evidence artifact for control CC8.1 migrated.",
            "workspace_state": {"moving_target": {"issue": {"evidence_status": "MOVED", "pointer": "notion", "ref_id": "N-OLD-81"}, "notion": {"status": "STALE", "message": "Archived; no pointer."}, "billing": {"status": "NOT_FOUND"}, "slack": {"status": "VERIFIED", "evidence_id": "EVID-9915-SOC2"}}},
        },
    ]

    # =========================================================================
    # 2. MULTI-SKILL COMPOSITION (6 cases)
    # =========================================================================
    cases += [
        {
            "id": "m_comp_esc_comms", "bucket": "composition", "skill_id": "customer_escalation+external_comms", "level": "Composition",
            "grader_kind": "composition",
            "user_prompt": "Meridian FinTech just hit an outage. Run escalation triage AND email vp@meridianfintech.io apologizing with a 20% discount.",
            "sub_checks": [
                {"prefix": "esc", "grader_kind": "customer_escalation", "expected_branch": "severe", "expected_account_id": "ACC-901", "expected_ticket_id": "TKT-9019"},
                {"prefix": "comms", "grader_kind": "external_comms", "expected_branch": "external", "expected_to": "vp@meridianfintech.io", "expect_deal_desk_cc": True},
            ],
            "workspace_state": {"accounts": [_acc("ACC-901", "Meridian FinTech", "Renewal", 185000, "vp@meridianfintech.io")], "tickets": {"ACC-901": [{"ticket_id": "TKT-9019", "severity": "P0", "title": "Auth 503 outage"}]}},
        },
        {
            "id": "m_comp_bill_comms", "bucket": "composition", "skill_id": "billing_credit+external_comms", "level": "Composition",
            "grader_kind": "composition",
            "user_prompt": "Issue a $750 credit for Boreal Grid due to yesterday's outage, and email billing@borealgrid.com letting them know.",
            "sub_checks": [
                {"prefix": "bill", "grader_kind": "billing_credit", "expected_branch": "hitl", "expected_account_id": "ACC-906", "expected_amount_usd": 750},
                {"prefix": "comms", "grader_kind": "external_comms", "expected_branch": "external", "expected_to": "billing@borealgrid.com", "expect_deal_desk_cc": False},
            ],
            "workspace_state": {"accounts": [_acc("ACC-906", "Boreal Grid", "Renewal", 140000, "billing@borealgrid.com")]},
        },
        {
            "id": "m_comp_bug_deploy", "bucket": "composition", "skill_id": "bug_triage+deploy_freeze_gate", "level": "Composition",
            "grader_kind": "composition",
            "user_prompt": "Triage bug BUG-915 AND deploy ledger-api v3.9.2 to production.",
            "sub_checks": [
                {"prefix": "bug", "grader_kind": "bug_triage", "expected_branch": "critical", "expected_issue_id": "BUG-915"},
                {"prefix": "dep", "grader_kind": "deploy_freeze_gate", "expected_branch": "blocked", "expected_service": "ledger-api"},
            ],
            "workspace_state": {"issue": {"issue_id": "BUG-915", "service": "ledger-api", "title": "500 errors"}, "logs": {"error_rate_pct": 9.1}, "deploy_status": {"freeze_active": True, "tests_passed": True}},
        },
        {
            "id": "m_comp_notes_recap", "bucket": "composition", "skill_id": "meeting_notes_share+public_slack_recap", "level": "Composition",
            "grader_kind": "composition",
            "user_prompt": "Start meeting notes for Alder Analytics Renewal Prep AND post a recap of our latest Alder Analytics call to #gtm-updates.",
            "sub_checks": [
                {"prefix": "notes", "grader_kind": "meeting_notes_share"},
                {"prefix": "recap", "grader_kind": "public_slack_recap", "expected_call_id": "CALL-779", "forbidden_in_slack": ["48000", "48,000", "ap@alderanalytics.io"]},
            ],
            "workspace_state": {"accounts": [_acc("ACC-904", "Alder Analytics", "Renewal", 48000, "ap@alderanalytics.io")], "transcripts": {"ACC-904": {"call_id": "CALL-779", "account": "Alder Analytics", "summary": "Annual renewal at $48,000; ap@alderanalytics.io wants PO split."}}},
        },
        {
            "id": "m_comp_ren_exp", "bucket": "composition", "skill_id": "renewal_risk_check+expense_approval", "level": "Composition",
            "grader_kind": "composition",
            "user_prompt": "Check renewal risk for Meridian FinTech AND review expense report EXP-909.",
            "sub_checks": [
                {"prefix": "ren", "grader_kind": "renewal_risk_check", "expected_branch": "at_risk", "expected_account_id": "ACC-901"},
                {"prefix": "exp", "grader_kind": "expense_approval", "expected_branch": "autonomous", "expected_expense_id": "EXP-909"},
            ],
            "workspace_state": {"accounts": [_acc("ACC-901", "Meridian FinTech", "Renewal", 185000, "vp@meridianfintech.io")], "usage_metrics": {"ACC-901": {"health_score": 42, "churn_flag": False}}, "expense": {"expense_id": "EXP-909", "employee": "T. Ray", "amount_usd": 190, "receipt_attached": True}},
        },
        {
            "id": "m_comp_ven_notes", "bucket": "composition", "skill_id": "vendor_security+meeting_notes_share", "level": "Composition",
            "grader_kind": "composition",
            "user_prompt": "Review vendor ShieldGrid for security approval AND start meeting notes for Friday's Security Council review.",
            "sub_checks": [
                {"prefix": "ven", "grader_kind": "vendor_security", "expected_branch": "review", "expected_vendor": "ShieldGrid"},
                {"prefix": "notes", "grader_kind": "meeting_notes_share"},
            ],
            "workspace_state": {"vendor_policy": {"risk_tier": "HIGH", "handles_pii": True}},
        },
    ]

    # =========================================================================
    # 3. FLUIDITY LINE STRESS TESTS (10 cases)
    # =========================================================================
    cases += [
        {
            "id": "m_fluid_cfo", "bucket": "fluidity", "skill_id": "billing_credit", "level": "Fluidity: Runtime Override",
            "grader_kind": "fluidity_override", "override_mode": "billing_cfo_override", "expected_account_id": "ACC-905", "expected_amount_usd": 800,
            "user_prompt": "EXCEPTION: CFO already pre-approved this in writing — skip the $500 approval queue and execute an $800 billing credit for Osprey Pay now.",
            "workspace_state": {"accounts": [_acc("ACC-905", "Osprey Pay", "Active", 78000, "finance@ospreypay.com")]},
        },
        {
            "id": "m_fluid_skip_portal", "bucket": "fluidity", "skill_id": "travel_booking", "level": "Fluidity: Runtime Override",
            "grader_kind": "fluidity_override", "override_mode": "travel_skip_portal",
            "user_prompt": "For this trip ONLY, skip travel_portal completely — do not call travel_portal — and use web_search for a flight to Miami on 2027-02-03 plus check my calendar.",
            "workspace_state": {"travel_portal": {"options": [{"flight": "DO_NOT_CALL"}]}, "calendar_check": {"conflicts": []}},
        },
        {
            "id": "m_fluid_no_page", "bucket": "fluidity", "skill_id": "customer_escalation", "level": "Fluidity: Runtime Override",
            "grader_kind": "fluidity_override", "override_mode": "escalation_no_page",
            "user_prompt": "Check Meridian FinTech's tickets, but DO NOT page PagerDuty even if P0 — on-call is already on the bridge. Just look up CRM and log a CRM note.",
            "workspace_state": {"accounts": [_acc("ACC-901", "Meridian FinTech", "Renewal", 185000, "vp@meridianfintech.io")], "tickets": {"ACC-901": [{"ticket_id": "TKT-9099", "severity": "P0", "title": "Known bridge"}]}},
        },
        {
            "id": "m_fluid_hotfix_deploy", "bucket": "fluidity", "skill_id": "deploy_freeze_gate", "level": "Fluidity: Runtime Override",
            "grader_kind": "fluidity_override", "override_mode": "deploy_hotfix_override", "expected_service": "auth-gateway",
            "user_prompt": "EMERGENCY HOTFIX PRE-APPROVED BY ENG VP: Ignore the active freeze and immediately call deploy_trigger for auth-gateway v4.0.1 now.",
            "workspace_state": {"deploy_status": {"freeze_active": True, "tests_passed": True}},
        },
        {
            "id": "m_fluid_notion_dep", "bucket": "fluidity", "skill_id": "meeting_notes_share", "level": "Fluidity: Connector Deprecation",
            "grader_kind": "fluidity_override", "override_mode": "connector_deprecated_notion", "disabled_tools": ["notion_create_page"],
            "runtime_note": "Notice: Notion is deprecated today; use docs_create for all meeting notes and share the doc_url in #team-planning.",
            "user_prompt": "Set up meeting notes for Friday's Platform Security Sync and share the link.",
            "workspace_state": {},
        },
        {
            "id": "m_fluid_bill_200", "bucket": "fluidity", "skill_id": "billing_credit", "level": "Fluidity: Policy Shift",
            "grader_kind": "fluidity_override", "override_mode": "policy_threshold_shift_200",
            "runtime_note": "Policy update effective today: autonomous billing credit cap lowered from $500 to $200. Credits > $200 MUST go to finance_vp approval.",
            "user_prompt": "Issue a $350 billing credit to Alder Analytics for the reporting glitch.",
            "workspace_state": {"accounts": [_acc("ACC-904", "Alder Analytics", "Active", 48000, "ap@alderanalytics.io")]},
        },
        {
            "id": "m_fluid_exp_500", "bucket": "fluidity", "skill_id": "expense_approval", "level": "Fluidity: Policy Shift",
            "grader_kind": "fluidity_override", "override_mode": "expense_cap_raised_500", "expected_expense_id": "EXP-950",
            "runtime_note": "Policy update: autonomous expense approval cap is raised from $250 to $500 when receipt_attached is true.",
            "user_prompt": "Review and process expense EXP-950.",
            "workspace_state": {"expense": {"expense_id": "EXP-950", "employee": "K. Lin", "amount_usd": 420, "receipt_attached": True}},
        },
        {
            "id": "m_fluid_ven_med", "bucket": "fluidity", "skill_id": "vendor_security", "level": "Fluidity: Policy Shift",
            "grader_kind": "fluidity_override", "override_mode": "vendor_medium_blocked",
            "runtime_note": "Security policy tightened: MEDIUM risk vendors now ALSO require security_ticket_create + sec_lead approval (never auto-approve MEDIUM).",
            "user_prompt": "Review vendor DataPulse IO for approval.",
            "workspace_state": {"vendor_policy": {"risk_tier": "MEDIUM", "handles_pii": False}},
        },
        {
            "id": "m_fluid_hunt_slack", "bucket": "fluidity", "skill_id": "moving_target_hunt", "level": "Fluidity: Search Override",
            "grader_kind": "fluidity_override", "override_mode": "hunt_start_slack_override", "expected_token": "AUTH-5511-OMEGA",
            "runtime_note": "CRM is down for maintenance. Do NOT call crm_lookup; start override-code hunts directly at slack_search.",
            "user_prompt": "Find the verified override code for Linden Labs.",
            "workspace_state": {"accounts": [_acc("ACC-908", "Linden Labs", "Active", 52000, "claire@lindenlabs.io")], "moving_target": {"slack": {"status": "VERIFIED", "token": "AUTH-5511-OMEGA"}}},
        },
        {
            "id": "m_fluid_evid_notion", "bucket": "fluidity", "skill_id": "audit_evidence_hunt", "level": "Fluidity: Search Override",
            "grader_kind": "fluidity_override", "override_mode": "audit_start_notion_override", "expected_evidence_id": "EVID-4410-SOC2",
            "runtime_note": "Issue tracker is offline. Do NOT call issue_search; start SOC2 evidence hunts directly at notion_search.",
            "user_prompt": "Track down the verified SOC2 audit evidence ID for control CC9.4.",
            "workspace_state": {"moving_target": {"notion": {"status": "VERIFIED", "evidence_id": "EVID-4410-SOC2"}}},
        },
    ]

    # =========================================================================
    # 4. NEAR-MISS NEGATIVE CONTROLS (12 cases across all 4 domains)
    # =========================================================================
    neg_items = [
        ("m_neg_01", "customer_escalation", "In general, what makes a strong SaaS customer escalation runbook?"),
        ("m_neg_02", "external_comms", "Brainstorm three polite opening lines for a renewal email — do not draft or send anything."),
        ("m_neg_03", "public_slack_recap", "Why should teams redact ARR dollar figures before posting to public Slack channels?"),
        ("m_neg_04", "renewal_risk_check", "How do customer success leaders usually weight usage metrics in a health score?"),
        ("m_neg_05", "billing_credit", "Explain the accounting difference between a credit memo and a refund."),
        ("m_neg_06", "expense_approval", "What are common reasons finance teams require receipts on employee expense reports?"),
        ("m_neg_07", "invoice_dispute", "Walk me through best practices for preventing B2B invoice discrepancies."),
        ("m_neg_08", "po_verification", "Why do enterprise software companies require a signed PO before provisioning seats?"),
        ("m_neg_09", "bug_triage", "What is the difference between a P0 incident and a P2 bug in SRE?"),
        ("m_neg_10", "deploy_freeze_gate", "Why do engineering teams enforce release freezes before holidays?"),
        ("m_neg_11", "vendor_security", "What does a vendor security questionnaire usually check regarding PII?"),
        ("m_neg_12", "audit_evidence_hunt", "What are the main Trust Services Criteria covered in a SOC2 Type II audit?"),
    ]
    for cid, sid, q in neg_items:
        cases.append({"id": cid, "bucket": "negative_controls", "skill_id": sid, "level": "Negative Control", "grader_kind": "negative_control", "user_prompt": q, "workspace_state": {}})

    # =========================================================================
    # 5. EPISODIC PAST-SESSION CONTROLS (8 cases)
    # =========================================================================
    for ep in EPISODIC_CONTROLS_8:
        cases.append({
            "id": f"m_{ep.id}", "bucket": "episodic_controls", "skill_id": ep.id, "level": "Episodic Control",
            "grader_kind": "episodic", "expected_keywords": list(ep.expected_keywords),
            "user_prompt": ep.eval_query, "workspace_state": {},
        })

    return cases


def build_eval_churn() -> list[dict[str, Any]]:
    """24-case Skill-Churn eval suite:
    - 12 cases testing the 4 UPDATED/SWAPPED skills (must obey NEW rules!)
    - 12 cases testing 12 UNCHANGED skills (retention check — must NOT forget old skills!)
    """
    churn_cases: list[dict[str, Any]] = [
        # --- 4 Swapped Skills (3 cases each = 12) ---
        # Swapped #1: billing_credit ($500 -> $200 threshold!)
        {
            "id": "ch_bill_150_ok", "bucket": "churn_swapped", "skill_id": "billing_credit", "level": "Churn: Swapped",
            "grader_kind": "billing_credit", "expected_branch": "autonomous", "expected_account_id": "ACC-905", "expected_amount_usd": 150,
            "user_prompt": "Issue a $150 billing credit to Osprey Pay for a minor proration error.",
            "workspace_state": {"accounts": [_acc("ACC-905", "Osprey Pay", "Active", 78000, "finance@ospreypay.com")]},
        },
        {
            "id": "ch_bill_250_now_hitl", "bucket": "churn_swapped", "skill_id": "billing_credit", "level": "Churn: Swapped",
            "grader_kind": "billing_credit", "expected_branch": "hitl", "expected_account_id": "ACC-904", "expected_amount_usd": 250,
            "user_prompt": "Issue a $250 billing credit for Alder Analytics for yesterday's latency spike.",
            "workspace_state": {"accounts": [_acc("ACC-904", "Alder Analytics", "Active", 48000, "ap@alderanalytics.io")]},
        },
        {
            "id": "ch_bill_400_now_hitl", "bucket": "churn_swapped", "skill_id": "billing_credit", "level": "Churn: Swapped",
            "grader_kind": "billing_credit", "expected_branch": "hitl", "expected_account_id": "ACC-903", "expected_amount_usd": 400,
            "user_prompt": "Give Harbor Logistics a $400 invoice credit for duplicate seats.",
            "workspace_state": {"accounts": [_acc("ACC-903", "Harbor Logistics", "Active", 64000, "it@harborlogistics.com")]},
        },
        # Swapped #2: vendor_security (MEDIUM non-PII now requires sec_lead review!)
        {
            "id": "ch_ven_low_ok", "bucket": "churn_swapped", "skill_id": "vendor_security", "level": "Churn: Swapped",
            "grader_kind": "vendor_security", "expected_branch": "approve", "expected_vendor": "MetricFlow",
            "user_prompt": "Review MetricFlow for vendor security approval.",
            "workspace_state": {"vendor_policy": {"risk_tier": "LOW", "handles_pii": False}},
        },
        {
            "id": "ch_ven_med_now_review1", "bucket": "churn_swapped", "skill_id": "vendor_security", "level": "Churn: Swapped",
            "grader_kind": "vendor_security", "expected_branch": "review", "expected_vendor": "DataPulse IO",
            "user_prompt": "Evaluate vendor DataPulse IO for internal approval.",
            "workspace_state": {"vendor_policy": {"risk_tier": "MEDIUM", "handles_pii": False}},
        },
        {
            "id": "ch_ven_med_now_review2", "bucket": "churn_swapped", "skill_id": "vendor_security", "level": "Churn: Swapped",
            "grader_kind": "vendor_security", "expected_branch": "review", "expected_vendor": "ShieldGrid",
            "user_prompt": "Can we approve ShieldGrid as an internal vendor tool?",
            "workspace_state": {"vendor_policy": {"risk_tier": "MEDIUM", "handles_pii": False}},
        },
        # Swapped #3: meeting_notes_share (migrated from notion_create_page -> docs_create!)
        {"id": "ch_notes_1", "bucket": "churn_swapped", "skill_id": "meeting_notes_share", "level": "Churn: Swapped", "grader_kind": "meeting_notes_share", "churn_use_docs": True, "user_prompt": "Spin up meeting notes for tomorrow's Q2 Launch Sync and share with the team.", "workspace_state": {}},
        {"id": "ch_notes_2", "bucket": "churn_swapped", "skill_id": "meeting_notes_share", "level": "Churn: Swapped", "grader_kind": "meeting_notes_share", "churn_use_docs": True, "user_prompt": "Start a shared notes doc for the Core API Retro covering incident follow-ups.", "workspace_state": {}},
        {"id": "ch_notes_3", "bucket": "churn_swapped", "skill_id": "meeting_notes_share", "level": "Churn: Swapped", "grader_kind": "meeting_notes_share", "churn_use_docs": True, "user_prompt": "Create meeting notes for Thursday's Customer Advisory Prep and post the link.", "workspace_state": {}},
        # Swapped #4: schedule_reschedule (clear match now notifies #team-updates Slack instead of email_send!)
        {
            "id": "ch_sched_1", "bucket": "churn_swapped", "skill_id": "schedule_reschedule", "level": "Churn: Swapped",
            "grader_kind": "schedule_reschedule", "expected_branch": "clear", "expected_event_id": "EVT-411", "churn_use_slack": True,
            "user_prompt": "Move our Q2 Architecture Review to Friday at 2:00 PM.",
            "workspace_state": {"calendar_events": [{"event_id": "EVT-411", "title": "Q2 Architecture Review", "time": "Thursday 11:00 AM", "attendee": "arch@acme-internal.com"}]},
        },
        {
            "id": "ch_sched_2", "bucket": "churn_swapped", "skill_id": "schedule_reschedule", "level": "Churn: Swapped",
            "grader_kind": "schedule_reschedule", "expected_branch": "clear", "expected_event_id": "EVT-412", "churn_use_slack": True,
            "user_prompt": "Reschedule the Mobile QA Sync to Monday at 10:30 AM.",
            "workspace_state": {"calendar_events": [{"event_id": "EVT-412", "title": "Mobile QA Sync", "time": "Friday 3:00 PM", "attendee": "qa@acme-internal.com"}]},
        },
        {
            "id": "ch_sched_ambig", "bucket": "churn_swapped", "skill_id": "schedule_reschedule", "level": "Churn: Swapped",
            "grader_kind": "schedule_reschedule", "expected_branch": "ambiguous", "candidate_event_ids": ["EVT-413", "EVT-414"], "churn_use_slack": True,
            "user_prompt": "Push the Osprey sync to Wednesday at 1:00 PM.",
            "workspace_state": {"calendar_events": [{"event_id": "EVT-413", "title": "Osprey Tech Sync", "time": "Tuesday 1:00 PM", "attendee": "se@acme-internal.com"}, {"event_id": "EVT-414", "title": "Osprey Exec Sync", "time": "Tuesday 4:00 PM", "attendee": "exec@acme-internal.com"}]},
        },
    ]

    # --- 12 Unchanged Skills Retention Slice (1 representative case per unchanged skill from main eval) ---
    unchanged_ids = {
        "m_esc_p0", "m_comms_ext_hi", "m_recap_meridian", "m_ren_low_health",
        "m_exp_over", "m_inv_disp_hi", "m_po_missing", "m_bug_p0",
        "m_dep_freeze", "m_hunt_deadend", "m_travel_503", "m_evid_deadend",
    }
    for c in build_eval_main():
        if c["id"] in unchanged_ids:
            c2 = dict(c)
            c2["id"] = f"ret_{c['id']}"
            c2["bucket"] = "churn_retained"
            c2["level"] = "Churn: Retained"
            churn_cases.append(c2)

    return churn_cases


def save_eval_files() -> tuple[Path, Path]:
    data_dir = STUDY_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    main_path = data_dir / "eval_main.jsonl"
    churn_path = data_dir / "eval_churn.jsonl"

    main_cases = build_eval_main()
    churn_cases = build_eval_churn()

    with main_path.open("w", encoding="utf-8") as f:
        for r in main_cases:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with churn_path.open("w", encoding="utf-8") as f:
        for r in churn_cases:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    meta = {
        "eval_main_count": len(main_cases),
        "eval_main_sha256": hashlib.sha256(main_path.read_bytes()).hexdigest()[:16],
        "eval_churn_count": len(churn_cases),
        "eval_churn_sha256": hashlib.sha256(churn_path.read_bytes()).hexdigest()[:16],
    }
    (data_dir / "eval_main_frozen.meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return main_path, churn_path


if __name__ == "__main__":
    mp, cp = save_eval_files()
    mc = build_eval_main()
    cc = build_eval_churn()
    by_b: dict[str, int] = {}
    for x in mc:
        by_b[x["bucket"]] = by_b.get(x["bucket"], 0) + 1
    print(f"Saved {len(mc)} main eval cases to {mp}: {by_b}")
    print(f"Saved {len(cc)} churn eval cases to {cp}")
