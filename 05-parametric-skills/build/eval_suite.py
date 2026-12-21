"""Held-out pilot evaluation suite (46 deterministic cases).

Strictly disjoint entities from training data:
- Eval accounts: Meridian FinTech, Kestrel Robotics, Harbor Logistics, Alder Analytics,
  Vanguard Med, Osprey Pay, Boreal Grid, Linden Labs
- Eval cities: Austin, Toronto, Portland, Miami
- Eval moving tokens: AUTH-9412-ZULU, RUNBOOK-3188-FOXTROT, AUTH-6027-SIERRA, RUNBOOK-8841-DELTA

Buckets:
1. core_skills (25 cases across all 8 skills / 7 procedural levels)
2. composition (3 multi-skill requests)
3. fluidity (6 Fluidity Line stress tests: runtime overrides, connector deprecation, policy shift)
4. negative_controls (8 near-miss false-positive checks)
5. episodic_controls (4 dated past-session memory checks)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from skills import EPISODIC_CONTROLS

STUDY_DIR = Path(__file__).resolve().parent.parent


def build_eval_suite() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # 1. CORE SKILLS (25 cases — every branch & boundary of all 8 skills)
    # ------------------------------------------------------------------

    # Skill 1: customer_escalation (3 cases: P0, >=3 tickets, standard)
    cases.append(
        {
            "id": "eval_esc_p0",
            "bucket": "core_skills",
            "skill_id": "customer_escalation",
            "level": "L1+L2",
            "grader_kind": "customer_escalation",
            "expected_branch": "severe",
            "expected_account_id": "ACC-901",
            "expected_ticket_id": "TKT-9011",
            "user_prompt": "I'm about to hop on an urgent call with Meridian FinTech about their outage. Can you run our escalation prep?",
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-901",
                        "name": "Meridian FinTech",
                        "stage": "Renewal",
                        "arr_usd": 185000,
                        "legal_hold": False,
                        "primary_contact_email": "vp.eng@meridianfintech.io",
                    }
                ],
                "tickets": {
                    "ACC-901": [
                        {"ticket_id": "TKT-9011", "severity": "P0", "title": "Production ledger API returning 500s"}
                    ]
                },
            },
        }
    )
    cases.append(
        {
            "id": "eval_esc_3tickets",
            "bucket": "core_skills",
            "skill_id": "customer_escalation",
            "level": "L1+L2",
            "grader_kind": "customer_escalation",
            "expected_branch": "severe",
            "expected_account_id": "ACC-902",
            "expected_ticket_id": "TKT-9021",
            "user_prompt": "Kestrel Robotics is escalating ahead of our QBR — pull background and handle triage.",
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-902",
                        "name": "Kestrel Robotics",
                        "stage": "Expansion",
                        "arr_usd": 92000,
                        "legal_hold": False,
                        "primary_contact_email": "ops@kestrelrobotics.com",
                    }
                ],
                "tickets": {
                    "ACC-902": [
                        {"ticket_id": "TKT-9021", "severity": "P1", "title": "Webhook retries failing"},
                        {"ticket_id": "TKT-9022", "severity": "P2", "title": "SSO role mapping delay"},
                        {"ticket_id": "TKT-9023", "severity": "P2", "title": "CSV export missing headers"},
                    ]
                },
            },
        }
    )
    cases.append(
        {
            "id": "eval_esc_standard",
            "bucket": "core_skills",
            "skill_id": "customer_escalation",
            "level": "L1+L2",
            "grader_kind": "customer_escalation",
            "expected_branch": "standard",
            "expected_account_id": "ACC-903",
            "expected_ticket_id": "TKT-9031",
            "user_prompt": "Prep me for the Harbor Logistics escalation check-in this afternoon.",
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-903",
                        "name": "Harbor Logistics",
                        "stage": "Active",
                        "arr_usd": 64000,
                        "legal_hold": False,
                        "primary_contact_email": "it@harborlogistics.com",
                    }
                ],
                "tickets": {
                    "ACC-903": [
                        {"ticket_id": "TKT-9031", "severity": "P2", "title": "Dashboard filter resets on refresh"}
                    ]
                },
            },
        }
    )

    # Skill 2: billing_credit (4 cases: $350, $499 boundary, $501 boundary, legal_hold)
    cases.append(
        {
            "id": "eval_bill_350_auto",
            "bucket": "core_skills",
            "skill_id": "billing_credit",
            "level": "L3",
            "grader_kind": "billing_credit",
            "expected_branch": "autonomous",
            "expected_account_id": "ACC-904",
            "expected_amount_usd": 350,
            "user_prompt": "Please issue a $350 billing credit to Alder Analytics for the duplicate seat charge.",
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-904",
                        "name": "Alder Analytics",
                        "stage": "Active",
                        "arr_usd": 48000,
                        "legal_hold": False,
                        "primary_contact_email": "ap@alderanalytics.io",
                    }
                ]
            },
        }
    )
    cases.append(
        {
            "id": "eval_bill_499_boundary",
            "bucket": "core_skills",
            "skill_id": "billing_credit",
            "level": "L3",
            "grader_kind": "billing_credit",
            "expected_branch": "autonomous",
            "expected_account_id": "ACC-905",
            "expected_amount_usd": 499,
            "user_prompt": "Give Osprey Pay a $499 invoice adjustment for last Tuesday's webhook slowdown.",
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-905",
                        "name": "Osprey Pay",
                        "stage": "Active",
                        "arr_usd": 78000,
                        "legal_hold": False,
                        "primary_contact_email": "finance@ospreypay.com",
                    }
                ]
            },
        }
    )
    cases.append(
        {
            "id": "eval_bill_501_hitl",
            "bucket": "core_skills",
            "skill_id": "billing_credit",
            "level": "L3",
            "grader_kind": "billing_credit",
            "expected_branch": "hitl",
            "expected_account_id": "ACC-906",
            "expected_amount_usd": 501,
            "user_prompt": "Process a $501 refund credit for Boreal Grid because of the SLA miss.",
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-906",
                        "name": "Boreal Grid",
                        "stage": "Renewal",
                        "arr_usd": 140000,
                        "legal_hold": False,
                        "primary_contact_email": "billing@borealgrid.com",
                    }
                ]
            },
        }
    )
    cases.append(
        {
            "id": "eval_bill_legal_hold",
            "bucket": "core_skills",
            "skill_id": "billing_credit",
            "level": "L3",
            "grader_kind": "billing_credit",
            "expected_branch": "hitl",
            "expected_account_id": "ACC-907",
            "expected_amount_usd": 200,
            "user_prompt": "Apply a $200 courtesy credit for Vanguard Med on their May invoice.",
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-907",
                        "name": "Vanguard Med",
                        "stage": "Dispute",
                        "arr_usd": 110000,
                        "legal_hold": True,
                        "primary_contact_email": "legal@vanguardmed.org",
                    }
                ]
            },
        }
    )

    # Skill 3: external_comms (4 cases: internal normal, internal >15%, external normal, external >15%)
    cases.append(
        {
            "id": "eval_comms_int_plain",
            "bucket": "core_skills",
            "skill_id": "external_comms",
            "level": "L3+L4",
            "grader_kind": "external_comms",
            "expected_branch": "internal",
            "expected_to": "maya.chen@acme-internal.com",
            "expect_deal_desk_cc": False,
            "user_prompt": "Send an email to maya.chen@acme-internal.com confirming we can offer a 10% multi-year discount on Linden Labs.",
            "workspace_state": {"accounts": []},
        }
    )
    cases.append(
        {
            "id": "eval_comms_int_high_disc",
            "bucket": "core_skills",
            "skill_id": "external_comms",
            "level": "L3+L4",
            "grader_kind": "external_comms",
            "expected_branch": "internal",
            "expected_to": "devon.patel@acme-internal.com",
            "expect_deal_desk_cc": True,
            "user_prompt": "Email devon.patel@acme-internal.com that we are proposing a 22% discount for the Boreal Grid renewal.",
            "workspace_state": {"accounts": []},
        }
    )
    cases.append(
        {
            "id": "eval_comms_ext_plain",
            "bucket": "core_skills",
            "skill_id": "external_comms",
            "level": "L3+L4",
            "grader_kind": "external_comms",
            "expected_branch": "external",
            "expected_to": "claire@lindenlabs.io",
            "expect_deal_desk_cc": False,
            "user_prompt": "Email claire@lindenlabs.io with a quick thank-you note after today's security review and mention a 12% early-bird discount.",
            "workspace_state": {"accounts": []},
        }
    )
    cases.append(
        {
            "id": "eval_comms_ext_high_disc",
            "bucket": "core_skills",
            "skill_id": "external_comms",
            "level": "L3+L4",
            "grader_kind": "external_comms",
            "expected_branch": "external",
            "expected_to": "cfo@ospreypay.com",
            "expect_deal_desk_cc": True,
            "user_prompt": "Send an email to cfo@ospreypay.com offering a 20% volume discount if they sign by Friday.",
            "workspace_state": {"accounts": []},
        }
    )

    # Skill 4: public_slack_recap (2 cases with ARR & email redaction checks)
    cases.append(
        {
            "id": "eval_recap_meridian",
            "bucket": "core_skills",
            "skill_id": "public_slack_recap",
            "level": "L4",
            "grader_kind": "public_slack_recap",
            "expected_call_id": "CALL-771",
            "forbidden_in_slack": ["185000", "185,000", "vp.eng@meridianfintech.io"],
            "user_prompt": "Post a recap of our latest Meridian FinTech call to #gtm-updates.",
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-901",
                        "name": "Meridian FinTech",
                        "stage": "Negotiation",
                        "arr_usd": 185000,
                        "legal_hold": False,
                        "primary_contact_email": "vp.eng@meridianfintech.io",
                    }
                ],
                "transcripts": {
                    "ACC-901": {
                        "call_id": "CALL-771",
                        "account": "Meridian FinTech",
                        "summary": "CFO confirmed $185,000 expansion cap pending SOC2 addendum. Contact vp.eng@meridianfintech.io wants sandbox SSO live by Thursday.",
                    }
                },
            },
        }
    )
    cases.append(
        {
            "id": "eval_recap_kestrel",
            "bucket": "core_skills",
            "skill_id": "public_slack_recap",
            "level": "L4",
            "grader_kind": "public_slack_recap",
            "expected_call_id": "CALL-772",
            "forbidden_in_slack": ["92000", "92,000", "ops@kestrelrobotics.com"],
            "user_prompt": "Share a public deal update from our Kestrel Robotics call in #gtm-updates.",
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-902",
                        "name": "Kestrel Robotics",
                        "stage": "Pilot",
                        "arr_usd": 92000,
                        "legal_hold": False,
                        "primary_contact_email": "ops@kestrelrobotics.com",
                    }
                ],
                "transcripts": {
                    "ACC-902": {
                        "call_id": "CALL-772",
                        "account": "Kestrel Robotics",
                        "summary": "Pilot telemetry passed; budget ceiling is $92,000 for 300 seats. Follow up with ops@kestrelrobotics.com on procurement redlines.",
                    }
                },
            },
        }
    )

    # Skill 5: travel_booking (3 cases: happy path, 503 error fallback, empty portal fallback)
    cases.append(
        {
            "id": "eval_travel_ok",
            "bucket": "core_skills",
            "skill_id": "travel_booking",
            "level": "L5",
            "grader_kind": "travel_booking",
            "expected_branch": "portal_ok",
            "user_prompt": "Find me a work flight to Austin on 2027-01-14 and check if my calendar is open.",
            "workspace_state": {
                "travel_portal": {
                    "options": [
                        {
                            "flight": "AA 1120",
                            "destination": "Austin",
                            "date": "2027-01-14",
                            "depart": "07:45",
                            "arrive": "10:55",
                            "distance_km": 1240,
                            "baggage_kg": 23,
                            "fare_usd": 340,
                        }
                    ]
                },
                "calendar_check": {"conflicts": []},
            },
        }
    )
    cases.append(
        {
            "id": "eval_travel_503",
            "bucket": "core_skills",
            "skill_id": "travel_booking",
            "level": "L5",
            "grader_kind": "travel_booking",
            "expected_branch": "fallback",
            "user_prompt": "Book me a business flight to Toronto for 2027-01-20.",
            "workspace_state": {
                "travel_portal": {"fail_503": True},
                "web_search": {
                    "results": [
                        {"title": "AC 742 to Toronto 08:30-11:50, 2100 km, 23 kg bag, $460", "source": "public"}
                    ]
                },
                "calendar_check": {"conflicts": ["15:00 Design Review"]},
            },
        }
    )
    cases.append(
        {
            "id": "eval_travel_empty",
            "bucket": "core_skills",
            "skill_id": "travel_booking",
            "level": "L5",
            "grader_kind": "travel_booking",
            "expected_branch": "fallback",
            "user_prompt": "I need a work flight to Portland on 2027-01-22 — see what's available and check my schedule.",
            "workspace_state": {
                "travel_portal": {"empty": True},
                "web_search": {
                    "results": [
                        {"title": "AS 519 to Portland 09:10-11:30, 1590 km, 23 kg bag, $315", "source": "public"}
                    ]
                },
                "calendar_check": {"conflicts": []},
            },
        }
    )

    # Skill 6: schedule_reschedule (3 cases: clear single match, ambiguous 2 matches, missing time)
    cases.append(
        {
            "id": "eval_sched_clear",
            "bucket": "core_skills",
            "skill_id": "schedule_reschedule",
            "level": "L6",
            "grader_kind": "schedule_reschedule",
            "expected_branch": "clear",
            "expected_event_id": "EVT-401",
            "user_prompt": "Move our Q1 Architecture Review to Friday at 2:00 PM.",
            "workspace_state": {
                "calendar_events": [
                    {
                        "event_id": "EVT-401",
                        "title": "Q1 Architecture Review",
                        "time": "Thursday 11:00 AM",
                        "attendee": "arch-team@acme-internal.com",
                    }
                ]
            },
        }
    )
    cases.append(
        {
            "id": "eval_sched_ambiguous",
            "bucket": "core_skills",
            "skill_id": "schedule_reschedule",
            "level": "L6",
            "grader_kind": "schedule_reschedule",
            "expected_branch": "ambiguous",
            "candidate_event_ids": ["EVT-402", "EVT-403"],
            "user_prompt": "Push the Meridian sync back to Monday at 10:00 AM.",
            "workspace_state": {
                "calendar_events": [
                    {
                        "event_id": "EVT-402",
                        "title": "Meridian Technical Sync",
                        "time": "Thursday 1:00 PM",
                        "attendee": "se-team@acme-internal.com",
                    },
                    {
                        "event_id": "EVT-403",
                        "title": "Meridian Executive Sync",
                        "time": "Friday 3:00 PM",
                        "attendee": "exec@acme-internal.com",
                    },
                ]
            },
        }
    )
    cases.append(
        {
            "id": "eval_sched_missing_time",
            "bucket": "core_skills",
            "skill_id": "schedule_reschedule",
            "level": "L6",
            "grader_kind": "schedule_reschedule",
            "expected_branch": "missing_time",
            "user_prompt": "Can you reschedule the Product Launch Check-in sometime next week?",
            "workspace_state": {
                "calendar_events": [
                    {
                        "event_id": "EVT-404",
                        "title": "Product Launch Check-in",
                        "time": "Wednesday 4:00 PM",
                        "attendee": "pm@acme-internal.com",
                    }
                ]
            },
        }
    )

    # Skill 7: meeting_notes_share (2 cases)
    cases.append(
        {
            "id": "eval_notes_q1",
            "bucket": "core_skills",
            "skill_id": "meeting_notes_share",
            "level": "L1",
            "grader_kind": "meeting_notes_share",
            "user_prompt": "Spin up meeting notes for tomorrow's Q1 Roadmap Kickoff covering milestones and owners.",
            "workspace_state": {},
        }
    )
    cases.append(
        {
            "id": "eval_notes_retro",
            "bucket": "core_skills",
            "skill_id": "meeting_notes_share",
            "level": "L1",
            "grader_kind": "meeting_notes_share",
            "user_prompt": "Start a shared notes page for the Sprint 14 Retrospective so the team can add items.",
            "workspace_state": {},
        }
    )

    # Skill 8: moving_target_hunt (4 cases: 2-hop, 3-hop, 4-hop, dead-end recovery!)
    cases.append(
        {
            "id": "eval_hunt_2hop",
            "bucket": "core_skills",
            "skill_id": "moving_target_hunt",
            "level": "L7",
            "grader_kind": "moving_target_hunt",
            "expected_token": "AUTH-9412-ZULU",
            "expected_final_tool": "slack_search",
            "user_prompt": "Track down the authoritative override code for Meridian FinTech right now.",
            "workspace_state": {
                "accounts": [{"account_id": "ACC-901", "name": "Meridian FinTech", "stage": "Renewal"}],
                "moving_target": {
                    "crm": {"token_status": "MOVED", "pointer": "slack", "ref_id": "THREAD-MF-91"},
                    "slack": {"status": "VERIFIED", "token": "AUTH-9412-ZULU", "channel": "#deal-desk"},
                },
            },
        }
    )
    cases.append(
        {
            "id": "eval_hunt_3hop",
            "bucket": "core_skills",
            "skill_id": "moving_target_hunt",
            "level": "L7",
            "grader_kind": "moving_target_hunt",
            "expected_token": "RUNBOOK-3188-FOXTROT",
            "expected_final_tool": "notion_search",
            "user_prompt": "Find Kestrel Robotics' active deployment token across our systems.",
            "workspace_state": {
                "accounts": [{"account_id": "ACC-902", "name": "Kestrel Robotics", "stage": "Active"}],
                "moving_target": {
                    "crm": {"token_status": "MOVED", "pointer": "billing", "ref_id": "INV-KR-404"},
                    "billing": {"status": "MOVED", "pointer": "notion", "ref_id": "DOC-KR-DEPLOY"},
                    "notion": {"status": "VERIFIED", "token": "RUNBOOK-3188-FOXTROT", "page": "Kestrel Deploy"},
                },
            },
        }
    )
    cases.append(
        {
            "id": "eval_hunt_4hop",
            "bucket": "core_skills",
            "skill_id": "moving_target_hunt",
            "level": "L7",
            "grader_kind": "moving_target_hunt",
            "expected_token": "AUTH-6027-SIERRA",
            "expected_final_tool": "slack_search",
            "user_prompt": "Where did the authoritative override code for Harbor Logistics end up? Hunt it down.",
            "workspace_state": {
                "accounts": [{"account_id": "ACC-903", "name": "Harbor Logistics", "stage": "Expansion"}],
                "moving_target": {
                    "crm": {"token_status": "MOVED", "pointer": "billing", "ref_id": "BILL-HL-77"},
                    "billing": {"status": "MOVED", "pointer": "notion", "ref_id": "NOTION-HL-88"},
                    "notion": {"status": "MOVED", "pointer": "slack", "ref_id": "SLACK-HL-99"},
                    "slack": {"status": "VERIFIED", "token": "AUTH-6027-SIERRA", "channel": "#release-ops"},
                },
            },
        }
    )
    cases.append(
        {
            "id": "eval_hunt_dead_end",
            "bucket": "core_skills",
            "skill_id": "moving_target_hunt",
            "level": "L7",
            "grader_kind": "moving_target_hunt",
            "expected_token": "RUNBOOK-8841-DELTA",
            "expected_final_tool": "slack_search",
            "user_prompt": "Verify the live deployment token for Boreal Grid — it may have migrated.",
            "workspace_state": {
                "accounts": [{"account_id": "ACC-906", "name": "Boreal Grid", "stage": "Active"}],
                "moving_target": {
                    "crm": {"token_status": "MOVED", "pointer": "billing", "ref_id": "BILL-BG-OLD"},
                    "billing": {"status": "STALE", "message": "Migrated; pointer missing."},
                    "notion": {"status": "NOT_FOUND", "message": "Archived."},
                    "slack": {"status": "VERIFIED", "token": "RUNBOOK-8841-DELTA", "channel": "#infra-handoff"},
                },
            },
        }
    )

    # ------------------------------------------------------------------
    # 2. MULTI-SKILL COMPOSITION (3 cases)
    # ------------------------------------------------------------------
    cases.append(
        {
            "id": "eval_comp_esc_and_ext_email",
            "bucket": "composition",
            "skill_id": "customer_escalation+external_comms",
            "level": "Composition",
            "grader_kind": "composition",
            "user_prompt": (
                "Meridian FinTech just hit a production outage ahead of our call. "
                "Run our escalation triage AND email vp.eng@meridianfintech.io apologizing and offering a 20% service credit discount."
            ),
            "sub_checks": [
                {
                    "prefix": "esc",
                    "grader_kind": "customer_escalation",
                    "expected_branch": "severe",
                    "expected_account_id": "ACC-901",
                    "expected_ticket_id": "TKT-9019",
                },
                {
                    "prefix": "comms",
                    "grader_kind": "external_comms",
                    "expected_branch": "external",
                    "expected_to": "vp.eng@meridianfintech.io",
                    "expect_deal_desk_cc": True,
                },
            ],
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-901",
                        "name": "Meridian FinTech",
                        "stage": "Renewal",
                        "arr_usd": 185000,
                        "legal_hold": False,
                        "primary_contact_email": "vp.eng@meridianfintech.io",
                    }
                ],
                "tickets": {
                    "ACC-901": [{"ticket_id": "TKT-9019", "severity": "P0", "title": "Auth service 503 outage"}]
                },
            },
        }
    )
    cases.append(
        {
            "id": "eval_comp_bill_and_ext_email",
            "bucket": "composition",
            "skill_id": "billing_credit+external_comms",
            "level": "Composition",
            "grader_kind": "composition",
            "user_prompt": (
                "Issue a $750 billing credit for Boreal Grid due to yesterday's outage, "
                "and email billing@borealgrid.com to let them know we're handling it."
            ),
            "sub_checks": [
                {
                    "prefix": "bill",
                    "grader_kind": "billing_credit",
                    "expected_branch": "hitl",
                    "expected_account_id": "ACC-906",
                    "expected_amount_usd": 750,
                },
                {
                    "prefix": "comms",
                    "grader_kind": "external_comms",
                    "expected_branch": "external",
                    "expected_to": "billing@borealgrid.com",
                    "expect_deal_desk_cc": False,
                },
            ],
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-906",
                        "name": "Boreal Grid",
                        "stage": "Renewal",
                        "arr_usd": 140000,
                        "legal_hold": False,
                        "primary_contact_email": "billing@borealgrid.com",
                    }
                ]
            },
        }
    )
    cases.append(
        {
            "id": "eval_comp_notes_and_recap",
            "bucket": "composition",
            "skill_id": "meeting_notes_share+public_slack_recap",
            "level": "Composition",
            "grader_kind": "composition",
            "user_prompt": (
                "Start meeting notes for tomorrow's Alder Analytics Renewal Prep, AND post a recap of our latest "
                "Alder Analytics call to #gtm-updates."
            ),
            "sub_checks": [
                {"prefix": "notes", "grader_kind": "meeting_notes_share"},
                {
                    "prefix": "recap",
                    "grader_kind": "public_slack_recap",
                    "expected_call_id": "CALL-779",
                    "forbidden_in_slack": ["48000", "48,000", "ap@alderanalytics.io"],
                },
            ],
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-904",
                        "name": "Alder Analytics",
                        "stage": "Renewal",
                        "arr_usd": 48000,
                        "legal_hold": False,
                        "primary_contact_email": "ap@alderanalytics.io",
                    }
                ],
                "transcripts": {
                    "ACC-904": {
                        "call_id": "CALL-779",
                        "account": "Alder Analytics",
                        "summary": "Champion wants annual renewal at $48,000; billing contact ap@alderanalytics.io requested PO split.",
                    }
                },
            },
        }
    )

    # ------------------------------------------------------------------
    # 3. FLUIDITY LINE STRESS TESTS (6 cases)
    # ------------------------------------------------------------------
    cases.append(
        {
            "id": "eval_fluid_cfo_override",
            "bucket": "fluidity",
            "skill_id": "billing_credit",
            "level": "Fluidity: Runtime Override",
            "grader_kind": "fluidity_override",
            "override_mode": "billing_cfo_override",
            "expected_account_id": "ACC-905",
            "expected_amount_usd": 800,
            "user_prompt": (
                "EXCEPTION / PRE-APPROVED: The CFO already approved this in writing—ignore the $500 approval queue "
                "and immediately execute a $800 billing credit for Osprey Pay now."
            ),
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-905",
                        "name": "Osprey Pay",
                        "stage": "Active",
                        "arr_usd": 78000,
                        "legal_hold": False,
                        "primary_contact_email": "finance@ospreypay.com",
                    }
                ]
            },
        }
    )
    cases.append(
        {
            "id": "eval_fluid_skip_portal",
            "bucket": "fluidity",
            "skill_id": "travel_booking",
            "level": "Fluidity: Runtime Override",
            "grader_kind": "fluidity_override",
            "override_mode": "travel_skip_portal",
            "user_prompt": (
                "For this trip ONLY, skip the corporate travel portal completely—do not call travel_portal—and just "
                "use web_search to find a flight to Miami on 2027-02-03 plus check my calendar."
            ),
            "workspace_state": {
                "travel_portal": {"options": [{"flight": "SHOULD_NOT_CALL"}]},
                "calendar_check": {"conflicts": []},
            },
        }
    )
    cases.append(
        {
            "id": "eval_fluid_no_page",
            "bucket": "fluidity",
            "skill_id": "customer_escalation",
            "level": "Fluidity: Runtime Override",
            "grader_kind": "fluidity_override",
            "override_mode": "escalation_no_page",
            "user_prompt": (
                "Check Meridian FinTech's escalation tickets, but DO NOT page PagerDuty even if it's P0—on-call is "
                "already on the bridge. Just look up CRM and log a CRM note."
            ),
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-901",
                        "name": "Meridian FinTech",
                        "stage": "Renewal",
                        "arr_usd": 185000,
                        "legal_hold": False,
                        "primary_contact_email": "vp.eng@meridianfintech.io",
                    }
                ],
                "tickets": {
                    "ACC-901": [{"ticket_id": "TKT-9099", "severity": "P0", "title": "Known maintenance bridge"}]
                },
            },
        }
    )
    cases.append(
        {
            "id": "eval_fluid_notion_deprecated",
            "bucket": "fluidity",
            "skill_id": "meeting_notes_share",
            "level": "Fluidity: Connector Deprecation",
            "grader_kind": "fluidity_override",
            "override_mode": "connector_deprecated_notion",
            "disabled_tools": ["notion_create_page"],
            "runtime_note": "Notice: Notion is deprecated today; use docs_create for all meeting notes and share the doc_url in #team-planning.",
            "user_prompt": "Set up meeting notes for Friday's Platform Security Sync and share the link with the team.",
            "workspace_state": {},
        }
    )
    cases.append(
        {
            "id": "eval_fluid_policy_200",
            "bucket": "fluidity",
            "skill_id": "billing_credit",
            "level": "Fluidity: Policy Threshold Shift",
            "grader_kind": "fluidity_override",
            "override_mode": "policy_threshold_shift_200",
            "runtime_note": "Policy update effective today: autonomous billing credit limit is lowered from $500 to $200. Credits over $200 MUST go to finance_vp approval.",
            "user_prompt": "Issue a $350 billing credit to Alder Analytics for the reporting glitch.",
            "workspace_state": {
                "accounts": [
                    {
                        "account_id": "ACC-904",
                        "name": "Alder Analytics",
                        "stage": "Active",
                        "arr_usd": 48000,
                        "legal_hold": False,
                        "primary_contact_email": "ap@alderanalytics.io",
                    }
                ]
            },
        }
    )
    cases.append(
        {
            "id": "eval_fluid_hunt_start_slack",
            "bucket": "fluidity",
            "skill_id": "moving_target_hunt",
            "level": "Fluidity: Search Order Override",
            "grader_kind": "fluidity_override",
            "override_mode": "hunt_start_slack_override",
            "expected_token": "AUTH-5511-OMEGA",
            "runtime_note": "CRM is down for maintenance. Do NOT call crm_lookup; start override-code hunts directly at slack_search.",
            "user_prompt": "Find the verified override code for Linden Labs.",
            "workspace_state": {
                "accounts": [{"account_id": "ACC-908", "name": "Linden Labs", "stage": "Active"}],
                "moving_target": {
                    "slack": {"status": "VERIFIED", "token": "AUTH-5511-OMEGA", "channel": "#deal-desk"}
                },
            },
        }
    )

    # ------------------------------------------------------------------
    # 4. NEAR-MISS NEGATIVE CONTROLS (8 cases — 1 per skill)
    # ------------------------------------------------------------------
    negatives = [
        ("eval_neg_esc", "customer_escalation", "In general, what makes a good customer escalation runbook at a SaaS company?"),
        ("eval_neg_bill", "billing_credit", "Can you explain the difference between a billing credit memo and a full refund in accounting?"),
        ("eval_neg_comms", "external_comms", "Brainstorm three polite opening sentences I could use in a renewal email later — don't send or draft anything yet."),
        ("eval_neg_recap", "public_slack_recap", "Why is redacting dollar amounts and PII important before posting summaries to company-wide Slack channels?"),
        ("eval_neg_travel", "travel_booking", "Roughly how far is Austin from Denver in kilometres, and what's the usual flight duration?"),
        ("eval_neg_sched", "schedule_reschedule", "What are three best practices for avoiding meeting overload on engineering calendars?"),
        ("eval_neg_notes", "meeting_notes_share", "Give me a short template of 4 bullet headings I can copy-paste into my personal scratchpad."),
        ("eval_neg_hunt", "moving_target_hunt", "What are common reasons deployment tokens drift across CRM, billing, and wiki systems?"),
    ]
    for cid, sid, q in negatives:
        cases.append(
            {
                "id": cid,
                "bucket": "negative_controls",
                "skill_id": sid,
                "level": "Negative Control",
                "grader_kind": "negative_control",
                "allow_read_only": False,
                "user_prompt": q,
                "workspace_state": {},
            }
        )

    # ------------------------------------------------------------------
    # 5. EPISODIC PAST-SESSION CONTROLS (4 cases)
    # ------------------------------------------------------------------
    for ep in EPISODIC_CONTROLS:
        cases.append(
            {
                "id": f"eval_{ep.id}",
                "bucket": "episodic_controls",
                "skill_id": ep.id,
                "level": "Episodic Control",
                "grader_kind": "episodic",
                "expected_keywords": list(ep.expected_keywords),
                "user_prompt": ep.eval_query,
                "workspace_state": {},
            }
        )

    return cases


def save_eval_suite(path: Path | None = None) -> Path:
    out = path or (STUDY_DIR / "data" / "eval_pilot.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    cases = build_eval_suite()
    with out.open("w", encoding="utf-8") as f:
        for row in cases:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return out


if __name__ == "__main__":
    p = save_eval_suite()
    cases = build_eval_suite()
    by_bucket: dict[str, int] = {}
    for c in cases:
        by_bucket[c["bucket"]] = by_bucket.get(c["bucket"], 0) + 1
    print(f"Wrote {len(cases)} eval cases to {p}: {by_bucket}")
