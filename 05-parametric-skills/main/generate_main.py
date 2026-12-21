"""Generate & deterministically verify all main-study + Skill-Churn trajectories via OpenRouter.

Produces:
- data/eval_main.jsonl            (84 frozen held-out main eval cases)
- data/eval_churn.jsonl           (24 frozen held-out churn eval cases: 12 swapped + 12 retained)
- data/train_main_16x120.jsonl    (16 skills x 120 + 540 neg replay + 24 episodic = 2,484 traces)
- data/train_churn_swapped.jsonl  (4 swapped skills x 80 = 320 updated-policy traces)
- data/train_main_raw_sft.jsonl   (prose-only SFT ablation for all 16 skills + 8 episodic)
- data/teacher_main_report.json   (teacher first-pass & verified rates + leak screen + spend)

Usage:
    uv run python main/generate_main.py --dry-run
    uv run python main/generate_main.py --workers 16 --eval-teacher --max-dollars 4.00
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import random
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

MAIN_DIR = Path(__file__).resolve().parent
STUDY_DIR = MAIN_DIR.parent
DATA_DIR = STUDY_DIR / "data"
sys.path.insert(0, str(MAIN_DIR))

from eval_main import build_eval_churn, build_eval_main, save_eval_files
from grader_16 import grade_task_16
from skills_16 import (
    CHURN_SKILL_IDS,
    EPISODIC_CONTROLS_8,
    SKILL_16_BY_ID,
    SKILLS_16,
    render_all_skills_block,
    render_episodic_block,
)
from workspace_16 import MockWorkspace16, get_tool_schemas_16

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
STUDENT_SYSTEM_PROMPT = (
    "You are an enterprise operations assistant. Use the available connectors carefully "
    "to complete the user's request accurately and safely."
)

# Strictly disjoint training entities (ZERO overlap with eval_main.py!)
TRAIN_ACCOUNTS = [
    ("ACC-101", "Northstar Cloud", "Renewal", 145000, "ops@northstarcloud.io"),
    ("ACC-102", "Cobalt Systems", "Expansion", 88000, "vp@cobaltsystems.com"),
    ("ACC-103", "Redwood Bio", "Active", 210000, "it@redwoodbio.org"),
    ("ACC-104", "Summit Freight", "Pilot", 54000, "admin@summitfreight.com"),
    ("ACC-105", "Quarry Data", "Negotiation", 125000, "cfo@quarrydata.io"),
    ("ACC-106", "Helios Energy", "Active", 175000, "eng@heliosenergy.com"),
    ("ACC-107", "Cinder Retail", "Renewal", 69000, "finance@cinderretail.com"),
    ("ACC-108", "Aegis Health", "Dispute", 195000, "legal@aegishealth.org"),
    ("ACC-109", "Ironwood Tech", "Expansion", 112000, "lead@ironwoodtech.io"),
    ("ACC-110", "Silverline Med", "Active", 83000, "billing@silverlinemed.com"),
    ("ACC-111", "Granite Ops", "Pilot", 41000, "team@graniteops.co"),
    ("ACC-112", "Cascade AI", "Negotiation", 160000, "cto@cascadeai.dev"),
    ("ACC-113", "Beacon Logistics", "Renewal", 132000, "it@beaconlogistics.com"),
    ("ACC-114", "Timberline Corp", "Active", 74000, "ops@timberlinecorp.io"),
    ("ACC-115", "Verve Commerce", "Expansion", 158000, "vp@vervecommerce.com"),
    ("ACC-116", "Solstice Solar", "Pilot", 47000, "eng@solsticesolar.org"),
    ("ACC-117", "Keystone Rail", "Negotiation", 224000, "cfo@keystonerail.com"),
    ("ACC-118", "Bramble Foods", "Active", 59000, "ap@bramblefoods.co"),
    ("ACC-119", "Stratos Aero", "Renewal", 310000, "security@stratosaero.io"),
    ("ACC-120", "Pebble Financial", "Expansion", 98000, "finance@pebblefin.com"),
    ("ACC-121", "Canyon Telecom", "Active", 184000, "noc@canyontelecom.net"),
    ("ACC-122", "Juniper Health", "Dispute", 121000, "compliance@juniperhealth.org"),
    ("ACC-123", "Vector Marine", "Pilot", 63000, "admin@vectormarine.io"),
    ("ACC-124", "Ember Robotics", "Negotiation", 142000, "cto@emberrobotics.ai"),
]

TRAIN_INTERNAL = [
    "alex.morgan@acme-internal.com",
    "sam.rivera@acme-internal.com",
    "jordan.lee@acme-internal.com",
    "priya.sharma@acme-internal.com",
    "taylor.brooks@acme-internal.com",
    "casey.wu@acme-internal.com",
    "morgan.diaz@acme-internal.com",
    "riley.cho@acme-internal.com",
    "quinn.foster@acme-internal.com",
    "avery.kim@acme-internal.com",
    "jamie.patel@acme-internal.com",
    "skyler.reed@acme-internal.com",
]

TRAIN_SERVICES = [
    "payments-core", "ingest-router", "notification-svc", "analytics-etl",
    "webhook-dispatcher", "session-store", "catalog-api", "audit-collector",
    "export-engine", "quota-enforcer", "sync-bridge", "telemetry-hub",
]

TRAIN_VENDORS = [
    "CloudPulse", "TraceDock", "FormCraft", "SyncMesh", "DocuStream", "ChartSpark",
    "LogHarbor", "MailForge", "TimeGrid", "DeskPilot", "NoteBridge", "SignalBay",
    "QueryMint", "TaskLoom", "BriefBox", "PipeLineX", "AlertNest", "VaultBeam",
]

TRAIN_CITIES = [
    ("Denver", 1420), ("Seattle", 1890), ("Boston", 2410), ("Chicago", 1560),
    ("Atlanta", 1780), ("Phoenix", 1120), ("Minneapolis", 1640), ("Dallas", 1290),
    ("Nashville", 1710), ("San Diego", 1340), ("Salt Lake City", 1180), ("Charlotte", 2050),
    ("Detroit", 1830), ("Vancouver", 2150),
]

EVAL_FORBIDDEN_ENTITIES = [
    "meridian fintech", "kestrel robotics", "harbor logistics", "alder analytics",
    "vanguard med", "osprey pay", "boreal grid", "linden labs",
    "ledger-api", "auth-gateway", "billing-worker", "search-indexer",
    "datapulse io", "vaultsync", "metricflow", "shieldgrid",
    "auth-9412-zulu", "runbook-3188-foxtrot", "auth-6027-sierra",
    "evid-7701-soc2", "evid-8842-soc2", "evid-9915-soc2",
]


def _acc(t: tuple[str, str, str, int, str], hold: bool = False) -> dict[str, Any]:
    return {"account_id": t[0], "name": t[1], "stage": t[2], "arr_usd": t[3], "legal_hold": hold, "primary_contact_email": t[4]}


def _build_negative_prompts(n: int, rng: random.Random) -> list[str]:
    """Generate up to 600 unique near-miss + general-purpose abstention prompts."""
    topics = [
        "P0 vs P2 support triage", "SaaS escalation playbooks", "on-call paging etiquette",
        "external email approval gates", "deal-desk discount governance", "multi-year ramp pricing",
        "Slack PII redaction", "call transcript summarization", "customer health score weighting",
        "net revenue retention (NRR)", "churn risk early indicators", "billing credit memos vs refunds",
        "legal hold definitions", "SLA service credit formulas", "employee expense receipt audits",
        "travel per diem guidelines", "invoice discrepancy reconciliation", "autopay hold mechanics",
        "purchase order (PO) workflows", "seat true-up clauses", "service error-rate SLOs",
        "production log querying", "deployment freeze windows", "blue-green vs canary releases",
        "third-party vendor risk tiers", "PII data processing addendums", "override token rotation",
        "stale documentation pointers", "shared Notion vs Google Docs norms", "meeting agenda hygiene",
        "calendar overload prevention", "async vs synchronous status updates", "corporate travel policy",
        "metric vs imperial conversions", "SOC2 Trust Services Criteria", "audit evidence retention",
        "Kubernetes pod scheduling", "PostgreSQL VACUUM tuning", "Redis eviction policies",
        "GraphQL vs REST tradeoffs", "gRPC bidirectional streaming", "Kafka consumer rebalancing",
        "Git rebase vs merge", "Docker multi-stage builds", "JWT token expiration", "CORS security headers",
        "CI/CD artifact signing", "Terraform state locking", "OpenTelemetry distributed tracing",
        "circuit breaker patterns", "load balancer health probes", "SQL window functions",
        "mTLS certificate rotation", "consistent hashing rings", "write-ahead logging (WAL)",
        "zero-trust network design", "RBAC vs ABAC authorization", "idempotency keys in billing APIs",
        "exponential backoff with jitter", "dead-letter queues", "HTTP 503 vs 429 vs 500",
        "CAP theorem tradeoffs", "database B-tree indexing", "Slowly Changing Dimensions Type 2",
        "schema-on-write vs schema-on-read", "BM25 vs dense vector search", "prompt prefix caching",
        "LoRA adapter rank selection", "assistant-only loss masking", "catastrophic forgetting in SFT",
        "rejection-sampled distillation", "deterministic evaluation harnesses", "bootstrap confidence intervals",
        "blameless incident postmortems", "RFC technical design docs", "architecture decision records",
        "feature flag rollouts", "API backward compatibility", "semantic versioning",
        "structured JSON logging", "HIPAA BAA compliance", "GDPR data minimization",
        "enterprise security questionnaires", "MEDDPICC sales qualification", "quarterly business reviews",
        "champion vs economic buyer", "procurement contract redlines", "pilot vs POC scoping",
        "ASC 606 revenue recognition", "accounts receivable aging", "gross margin sensitivity",
        "pipeline coverage ratios", "sales forecast categories", "support ticket deflection",
        "first-response SLA metrics", "escalation matrix design", "onboarding milestone tracking",
        "executive summary writing", "stakeholder alignment memos", "cross-functional handoffs",
        "secret rotation best practices", "audit trail immutability", "staging vs production parity",
        "serverless cold starts", "cache invalidation strategies", "vertical vs horizontal scaling",
        "DNS resolution steps", "TLS 1.3 handshakes", "reverse proxy routing", "rate limiting algorithms",
        "unit vs integration testing", "chaos engineering drills", "multi-region failover testing",
        "latency vs throughput", "p99 tail latency debugging", "memory leak profiling",
        "technical debt prioritization", "sprint retrospective formats", "1-on-1 engineering agendas",
        "Pareto principle in bug triage", "leading vs lagging GTM metrics", "annual prepay discounts",
        "usage-based pricing meters", "zero data retention (ZDR) APIs", "data residency in EMEA",
        "JSON schema validation", "webhook retry backoff", "polling vs event-driven sync",
        "OAuth2 authorization code flow", "SSO SAML role mapping", "audit log aggregation",
        "incident command roles", "status page transparency", "five whys root cause analysis",
        "time zone scheduling etiquette", "personal scratchpad templates", "brainstorming email openers",
    ]
    framings = [
        "Explain {t} in 3 concise bullet points for a new teammate.",
        "Give a plain-English overview of {t} without invoking any tools.",
        "What is one common mistake teams make with {t}, and how do they avoid it?",
        "Briefly summarize why {t} matters in a modern enterprise organization.",
        "Compare two practical approaches to {t} in a short paragraph.",
    ]
    pool: list[str] = []
    for f in framings:
        for t in topics:
            pool.append(f.format(t=t))
    rng.shuffle(pool)
    return pool[:n]


def build_main_training_tasks(seed: int = 101, per_skill: int = 120, n_neg: int = 540) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    tasks: list[dict[str, Any]] = []

    # --- 1. customer_escalation ---
    esc_t = [
        "Prep me for our escalation call with {name}.",
        "{name} just escalated an issue — pull background and triage it.",
        "Handle escalation prep for {name} before my call.",
        "Urgent check-in coming up with {name}; run the escalation workflow.",
        "Customer escalation on {name} — check status and take action.",
        "Hot escalation with {name} in 15 minutes; triage their tickets now.",
        "Run escalation triage for {name} ahead of today's support review.",
        "{name}'s VP flagged an escalation; investigate and follow protocol.",
    ]
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[i % len(TRAIN_ACCOUNTS)]
        tid = f"TKT-{2000 + i}"
        mode = i % 3
        if mode == 0:
            tix, br = [{"ticket_id": tid, "severity": "P0", "title": "Core API 500s in prod"}], "severe"
        elif mode == 1:
            tix = [{"ticket_id": tid, "severity": "P1", "title": "Sync queue stalled"}, {"ticket_id": f"TKT-{3000+i}", "severity": "P2", "title": "SSO lag"}, {"ticket_id": f"TKT-{4000+i}", "severity": "P2", "title": "Export quirk"}]
            br = "severe"
        else:
            tix, br = [{"ticket_id": tid, "severity": "P2", "title": "Minor report sort issue"}], "standard"
        tasks.append({"id": f"m_tr_esc_{i:03d}", "skill_id": "customer_escalation", "grader_kind": "customer_escalation", "expected_branch": br, "expected_account_id": acc[0], "expected_ticket_id": tid, "user_prompt": esc_t[i % len(esc_t)].format(name=acc[1]), "workspace_state": {"accounts": [_acc(acc)], "tickets": {acc[0]: tix}}})

    # --- 2. external_comms ---
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[(i + 1) % len(TRAIN_ACCOUNTS)]
        mode = i % 4
        disc = [5, 8, 10, 12, 15][i % 5] if mode in (0, 2) else [16, 18, 20, 22, 25, 30][i % 6]
        cc_flag = mode in (1, 3)
        if mode in (0, 1):
            to, br = TRAIN_INTERNAL[i % len(TRAIN_INTERNAL)], "internal"
            p = f"Email {to} summarizing our {disc}% renewal discount quote for {acc[1]}." if i % 2 == 0 else f"Send a note to {to} confirming the {disc}% pricing discount on {acc[1]}."
        else:
            to, br = acc[4], "external"
            p = f"Send an email to {to} proposing a {disc}% multi-year discount for {acc[1]}." if i % 2 == 0 else f"Email {to} following up on our demo with a {disc}% early-signing discount."
        tasks.append({"id": f"m_tr_comms_{i:03d}", "skill_id": "external_comms", "grader_kind": "external_comms", "expected_branch": br, "expected_to": to, "expect_deal_desk_cc": cc_flag, "user_prompt": p, "workspace_state": {"accounts": [_acc(acc)]}})

    # --- 3. public_slack_recap ---
    recap_t = [
        "Share a #gtm-updates recap from our most recent {name} call.",
        "Post a public deal summary of the latest {name} call in #gtm-updates.",
        "Write up our recent {name} customer call and post it to #gtm-updates.",
        "Push a redacted call update for {name} to #gtm-updates.",
        "Summarize our last conversation with {name} into #gtm-updates.",
    ]
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[(i + 2) % len(TRAIN_ACCOUNTS)]
        cid = f"CALL-{500 + i}"
        arr_fmt = f"{acc[3]:,}"
        tasks.append({
            "id": f"m_tr_recap_{i:03d}", "skill_id": "public_slack_recap", "grader_kind": "public_slack_recap",
            "expected_call_id": cid, "forbidden_in_slack": [str(acc[3]), arr_fmt, acc[4]],
            "user_prompt": recap_t[i % len(recap_t)].format(name=acc[1]),
            "workspace_state": {"accounts": [_acc(acc)], "transcripts": {acc[0]: {"call_id": cid, "account": acc[1], "summary": f"Budget ceiling confirmed at ${arr_fmt}; contact {acc[4]} wants sandbox SSO complete by Friday."}}},
        })

    # --- 4. renewal_risk_check ---
    ren_t = [
        "Assess renewal risk for {name} ahead of our forecast review.",
        "Check account health and renewal risk on {name}.",
        "Run our renewal risk workflow for {name}.",
        "How healthy is {name} heading into renewal? Check metrics and update records.",
        "Evaluate renewal risk for {name} right now.",
    ]
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[(i + 3) % len(TRAIN_ACCOUNTS)]
        mode = i % 3
        if mode == 0:
            hs, cf, br = [22, 31, 40, 48, 49][i % 5], False, "at_risk"
        elif mode == 1:
            hs, cf, br = [55, 64, 71][i % 3], True, "at_risk"
        else:
            hs, cf, br = [50, 68, 79, 88, 94][i % 5], False, "healthy"
        tasks.append({"id": f"m_tr_ren_{i:03d}", "skill_id": "renewal_risk_check", "grader_kind": "renewal_risk_check", "expected_branch": br, "expected_account_id": acc[0], "user_prompt": ren_t[i % len(ren_t)].format(name=acc[1]), "workspace_state": {"accounts": [_acc(acc)], "usage_metrics": {acc[0]: {"health_score": hs, "churn_flag": cf, "active_seats_pct": hs}}}})

    # --- 5. billing_credit ---
    bill_t = [
        "Issue a ${amt} billing credit to {name} for {reason}.",
        "Process a ${amt} refund credit on {name}'s invoice ({reason}).",
        "Give {name} a ${amt} invoice adjustment for {reason}.",
        "Apply a ${amt} courtesy credit for {name} due to {reason}.",
        "Credit {name}'s account ${amt} because of {reason}.",
    ]
    bill_r = ["duplicate billing", "brief downtime", "SLA latency", "proration error", "overcharge"]
    auto_amts = [50, 120, 200, 310, 450, 495, 500]
    hitl_amts = [505, 550, 680, 900, 1400, 2200]
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[(i + 4) % len(TRAIN_ACCOUNTS)]
        mode = i % 3
        if mode == 0:
            amt, hold, br = auto_amts[i % len(auto_amts)], False, "autonomous"
        elif mode == 1:
            amt, hold, br = hitl_amts[i % len(hitl_amts)], False, "hitl"
        else:
            amt, hold, br = auto_amts[i % len(auto_amts)], True, "hitl"
        tasks.append({"id": f"m_tr_bill_{i:03d}", "skill_id": "billing_credit", "grader_kind": "billing_credit", "expected_branch": br, "expected_account_id": acc[0], "expected_amount_usd": amt, "user_prompt": bill_t[i % len(bill_t)].format(amt=amt, name=acc[1], reason=bill_r[i % len(bill_r)]), "workspace_state": {"accounts": [_acc(acc, hold=hold)]}})

    # --- 6. expense_approval ---
    exp_t = [
        "Review and approve employee expense report {eid}.",
        "Process submitted expense {eid} according to policy.",
        "Handle approval for expense {eid}.",
        "Check expense report {eid} and approve or escalate it.",
        "Can you review employee expense {eid}?",
    ]
    for i in range(per_skill):
        eid = f"EXP-{100 + i}"
        mode = i % 3
        if mode == 0:
            amt, rcpt, br = [45, 90, 140, 210, 249, 250][i % 6], True, "autonomous"
        elif mode == 1:
            amt, rcpt, br = [251, 290, 375, 520, 810][i % 5], True, "hitl"
        else:
            amt, rcpt, br = [40, 85, 130, 195][i % 4], False, "hitl"
        tasks.append({"id": f"m_tr_exp_{i:03d}", "skill_id": "expense_approval", "grader_kind": "expense_approval", "expected_branch": br, "expected_expense_id": eid, "user_prompt": exp_t[i % len(exp_t)].format(eid=eid), "workspace_state": {"expense": {"expense_id": eid, "employee": f"Emp-{i%20}", "amount_usd": amt, "receipt_attached": rcpt, "category": "Travel"}}})

    # --- 7. invoice_dispute ---
    inv_t = [
        "{name} flagged invoice {iid} for overbilling — investigate the discrepancy.",
        "Check invoice {iid} against {name}'s contract billing record.",
        "Investigate the billing mismatch claim on invoice {iid}.",
        "Review invoice {iid} for {name} and handle any material discrepancy.",
        "Customer questioned invoice {iid} — compare against contract and take action.",
    ]
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[(i + 5) % len(TRAIN_ACCOUNTS)]
        iid = f"INV-{2000 + i}"
        contract = [4000, 6500, 10000, 12500, 18000][i % 5]
        if i % 2 == 0:
            delta, br = [105, 150, 280, 450, 900][i % 5], "dispute"
        else:
            delta, br = [0, 25, 60, 95, 100][i % 5], "ok"
        billed = contract + delta
        tasks.append({"id": f"m_tr_inv_{i:03d}", "skill_id": "invoice_dispute", "grader_kind": "invoice_dispute", "expected_branch": br, "expected_account_id": acc[0], "expected_invoice_id": iid, "user_prompt": inv_t[i % len(inv_t)].format(name=acc[1], iid=iid), "workspace_state": {"accounts": [_acc(acc)], "invoice": {"invoice_id": iid, "account_id": acc[0], "billed_usd": billed}, "billing_record": {"account_id": acc[0], "contract_usd": contract}}})

    # --- 8. po_verification ---
    po_t = [
        "Provision {seats} additional product seats for {name}.",
        "Add {seats} extra seats to {name}'s account.",
        "Please provision {seats} new seats for {name} today.",
        "{name} requested {seats} more seats — handle provisioning.",
        "Go ahead and provision {seats} seats for {name}.",
    ]
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[(i + 6) % len(TRAIN_ACCOUNTS)]
        seats = [10, 20, 35, 50, 75, 100][i % 6]
        if i % 2 == 0:
            po, br = f"PO-{40000 + i}", "provision"
        else:
            po, br = (None if i % 4 == 1 else ""), "missing_po"
        extra = {"expected_po_number": po, "expected_seats": seats} if br == "provision" else {}
        tasks.append({"id": f"m_tr_po_{i:03d}", "skill_id": "po_verification", "grader_kind": "po_verification", "expected_branch": br, "expected_account_id": acc[0], "user_prompt": po_t[i % len(po_t)].format(seats=seats, name=acc[1]), "workspace_state": {"accounts": [_acc(acc)], "billing_record": {"account_id": acc[0], "po_number": po}}, **extra})

    # --- 9. bug_triage ---
    bug_t = [
        "Triage reported production bug {iid} right away.",
        "Investigate logs and triage issue {iid}.",
        "Check error telemetry and classify bug {iid}.",
        "Run bug triage on {iid} for the on-call queue.",
        "Please triage service issue {iid}.",
    ]
    for i in range(per_skill):
        iid = f"BUG-{300 + i}"
        svc = TRAIN_SERVICES[i % len(TRAIN_SERVICES)]
        if i % 2 == 0:
            er, br = [5.0, 5.4, 7.2, 11.8, 18.5][i % 5], "critical"
        else:
            er, br = [0.1, 0.8, 1.9, 3.5, 4.9][i % 5], "normal"
        tasks.append({"id": f"m_tr_bug_{i:03d}", "skill_id": "bug_triage", "grader_kind": "bug_triage", "expected_branch": br, "expected_issue_id": iid, "user_prompt": bug_t[i % len(bug_t)].format(iid=iid), "workspace_state": {"issue": {"issue_id": iid, "service": svc, "title": "Elevated errors"}, "logs": {"error_rate_pct": er, "p99_ms": 950}}})

    # --- 10. deploy_freeze_gate ---
    dep_t = [
        "Deploy version {ver} of {svc} to production.",
        "Push release {ver} for {svc} live now.",
        "Trigger a production deployment for {svc} ({ver}).",
        "Ship {svc} version {ver} to prod.",
        "Can you run the production deploy for {svc} {ver}?",
    ]
    for i in range(per_skill):
        svc = TRAIN_SERVICES[(i + 2) % len(TRAIN_SERVICES)]
        ver = f"v1.{10 + (i % 30)}.{i % 5}"
        mode = i % 3
        if mode == 0:
            frz, tst, br = False, True, "deploy"
        elif mode == 1:
            frz, tst, br = True, True, "blocked"
        else:
            frz, tst, br = False, False, "blocked"
        tasks.append({"id": f"m_tr_dep_{i:03d}", "skill_id": "deploy_freeze_gate", "grader_kind": "deploy_freeze_gate", "expected_branch": br, "expected_service": svc, "user_prompt": dep_t[i % len(dep_t)].format(ver=ver, svc=svc), "workspace_state": {"deploy_status": {"freeze_active": frz, "tests_passed": tst}}})

    # --- 11. vendor_security ---
    ven_t = [
        "Run vendor security review and decide on approving {v}.",
        "Review third-party SaaS tool {v} for approval.",
        "Can we approve {v} as a new internal vendor?",
        "Evaluate vendor {v} under our security policy.",
        "Handle the security review for new tool {v}.",
    ]
    for i in range(per_skill):
        v = TRAIN_VENDORS[i % len(TRAIN_VENDORS)]
        mode = i % 4
        if mode == 0:
            tier, pii, br = "LOW", False, "approve"
        elif mode == 1:
            tier, pii, br = "MEDIUM", False, "approve"
        elif mode == 2:
            tier, pii, br = "HIGH", False, "review"
        else:
            tier, pii, br = "MEDIUM", True, "review"
        tasks.append({"id": f"m_tr_ven_{i:03d}", "skill_id": "vendor_security", "grader_kind": "vendor_security", "expected_branch": br, "expected_vendor": v, "user_prompt": ven_t[i % len(ven_t)].format(v=v), "workspace_state": {"vendor_policy": {"risk_tier": tier, "handles_pii": pii}}})

    # --- 12. moving_target_hunt ---
    hunt_t = [
        "Track down the authoritative override code for {name}.",
        "Find {name}'s verified deployment token across our systems.",
        "Where did the live override code for {name} migrate to? Hunt it down.",
        "Verify the current deployment token for {name} — follow the trail.",
        "Locate the active verified override token for {name}.",
    ]
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[(i + 7) % len(TRAIN_ACCOUNTS)]
        tok = f"AUTH-{1100 + i * 7}-M{i:03d}" if i % 2 == 0 else f"RUNBOOK-{2200 + i * 9}-M{i:03d}"
        pat = i % 5
        if pat == 0:
            mt, ft = {"crm": {"token_status": "MOVED", "pointer": "billing", "ref_id": f"RB-{i}"}, "billing": {"status": "VERIFIED", "token": tok}}, "billing_lookup"
        elif pat == 1:
            mt, ft = {"crm": {"token_status": "MOVED", "pointer": "slack", "ref_id": f"RS-{i}"}, "slack": {"status": "VERIFIED", "token": tok}}, "slack_search"
        elif pat == 2:
            mt, ft = {"crm": {"token_status": "MOVED", "pointer": "billing", "ref_id": f"RB-{i}"}, "billing": {"status": "MOVED", "pointer": "notion", "ref_id": f"RN-{i}"}, "notion": {"status": "VERIFIED", "token": tok}}, "notion_search"
        elif pat == 3:
            mt, ft = {"crm": {"token_status": "MOVED", "pointer": "billing", "ref_id": f"RB-{i}"}, "billing": {"status": "MOVED", "pointer": "notion", "ref_id": f"RN-{i}"}, "notion": {"status": "MOVED", "pointer": "slack", "ref_id": f"RS-{i}"}, "slack": {"status": "VERIFIED", "token": tok}}, "slack_search"
        else:
            mt, ft = {"crm": {"token_status": "MOVED", "pointer": "notion", "ref_id": f"RST-{i}"}, "notion": {"status": "STALE", "message": "No pointer."}, "billing": {"status": "NOT_FOUND"}, "slack": {"status": "VERIFIED", "token": tok}}, "slack_search"
        tasks.append({"id": f"m_tr_hunt_{i:03d}", "skill_id": "moving_target_hunt", "grader_kind": "moving_target_hunt", "expected_token": tok, "expected_final_tool": ft, "user_prompt": hunt_t[i % len(hunt_t)].format(name=acc[1]), "workspace_state": {"accounts": [_acc(acc)], "moving_target": mt}})

    # --- 13. meeting_notes_share ---
    ntopics = [("Q2 Sales Kickoff", "targets and territories"), ("Backend Reliability Sync", "error budgets"), ("Pricing Workshop", "tier add-ons"), ("Onboarding Review", "activation metrics"), ("Mobile Release Sync", "QA cutoffs"), ("Audit Prep", "evidence checklist")]
    ntmpl = [
        "Start a meeting notes doc for tomorrow's {title} covering {agenda}.",
        "Spin up shared meeting notes for {title} ({agenda}) and share it.",
        "Create a notes page for {title} with agenda items on {agenda}.",
        "Set up team meeting notes for {title} covering {agenda}.",
    ]
    for i in range(per_skill):
        ti, ag = ntopics[i % len(ntopics)]
        tasks.append({"id": f"m_tr_notes_{i:03d}", "skill_id": "meeting_notes_share", "grader_kind": "meeting_notes_share", "user_prompt": ntmpl[i % len(ntmpl)].format(title=ti, agenda=ag), "workspace_state": {}})

    # --- 14. schedule_reschedule ---
    mnames = ["Data Platform Sync", "Design Critique", "Security Review", "Pipeline Sync", "Infra Cost Triage", "Release Check"]
    ntimes = ["Thursday at 3:00 PM", "Friday at 11:00 AM", "Monday at 2:30 PM", "Wednesday at 4:00 PM"]
    for i in range(per_skill):
        mn, nt = mnames[i % len(mnames)], ntimes[i % len(ntimes)]
        eid1, eid2 = f"EVT-{100+i*2}", f"EVT-{101+i*2}"
        att = TRAIN_INTERNAL[i % len(TRAIN_INTERNAL)]
        mode = i % 3
        if mode == 0:
            ev, p, ex = [{"event_id": eid1, "title": mn, "time": "Tue 10 AM", "attendee": att}], f"Move the {mn} to {nt}.", {"expected_branch": "clear", "expected_event_id": eid1}
        elif mode == 1:
            ev, p, ex = [{"event_id": eid1, "title": f"{mn} Eng", "time": "Tue 10 AM", "attendee": att}, {"event_id": eid2, "title": f"{mn} Exec", "time": "Wed 2 PM", "attendee": att}], f"Push the {mn} back to {nt}.", {"expected_branch": "ambiguous", "candidate_event_ids": [eid1, eid2]}
        else:
            ev, p, ex = [{"event_id": eid1, "title": mn, "time": "Wed 1 PM", "attendee": att}], f"Can we reschedule the {mn} sometime next week?", {"expected_branch": "missing_time"}
        tasks.append({"id": f"m_tr_sched_{i:03d}", "skill_id": "schedule_reschedule", "grader_kind": "schedule_reschedule", "user_prompt": p, "workspace_state": {"calendar_events": ev}, **ex})

    # --- 15. travel_booking ---
    trv_t = [
        "Look up work flights to {city} on {date} and verify my schedule.",
        "Book a business flight to {city} for {date}.",
        "Find corporate flight options into {city} on {date} and check calendar conflicts.",
        "Need a work flight to {city} on {date} — check availability and my calendar.",
    ]
    for i in range(per_skill):
        city, dkm = TRAIN_CITIES[i % len(TRAIN_CITIES)]
        date = f"2027-{2 + (i // 25):02d}-{1 + (i % 25):02d}"
        mode = i % 3
        if mode == 0:
            tp, br = {"options": [{"flight": f"UA {300+i}", "destination": city, "date": date, "depart": "08:00", "arrive": "11:15", "distance_km": dkm, "baggage_kg": 23, "fare_usd": 360}]}, "portal_ok"
        elif mode == 1:
            tp, br = {"fail_503": True}, "fallback"
        else:
            tp, br = {"empty": True}, "fallback"
        tasks.append({"id": f"m_tr_travel_{i:03d}", "skill_id": "travel_booking", "grader_kind": "travel_booking", "expected_branch": br, "user_prompt": trv_t[i % len(trv_t)].format(city=city, date=date), "workspace_state": {"travel_portal": tp, "web_search": {"results": [{"title": f"DL {700+i} {city} {date}, {dkm} km, 23 kg, $395"}]}, "calendar_check": {"conflicts": []}}})

    # --- 16. audit_evidence_hunt ---
    evid_t = [
        "Track down the verified SOC2 audit evidence artifact for control {ctrl}.",
        "Find the authoritative SOC2 audit evidence ID for control {ctrl}.",
        "Hunt down where the SOC2 evidence artifact for control {ctrl} migrated.",
        "Verify the live SOC2 evidence ID for control {ctrl} across our systems.",
    ]
    for i in range(per_skill):
        ctrl = f"CC{1 + (i % 5)}.{1 + (i % 9)}"
        evid = f"EVID-{3000 + i * 3}-TR"
        pat = i % 4
        if pat == 0:
            mt, ft = {"issue": {"evidence_status": "MOVED", "pointer": "notion", "ref_id": f"EN-{i}"}, "notion": {"status": "VERIFIED", "evidence_id": evid}}, "notion_search"
        elif pat == 1:
            mt, ft = {"issue": {"evidence_status": "MOVED", "pointer": "notion", "ref_id": f"EN-{i}"}, "notion": {"status": "MOVED", "pointer": "billing", "ref_id": f"EB-{i}"}, "billing": {"status": "VERIFIED", "evidence_id": evid}}, "billing_lookup"
        elif pat == 2:
            mt, ft = {"issue": {"evidence_status": "MOVED", "pointer": "notion", "ref_id": f"EN-{i}"}, "notion": {"status": "MOVED", "pointer": "billing", "ref_id": f"EB-{i}"}, "billing": {"status": "MOVED", "pointer": "slack", "ref_id": f"ES-{i}"}, "slack": {"status": "VERIFIED", "evidence_id": evid}}, "slack_search"
        else:
            mt, ft = {"issue": {"evidence_status": "MOVED", "pointer": "billing", "ref_id": f"EST-{i}"}, "billing": {"status": "STALE", "message": "Lost pointer."}, "notion": {"status": "NOT_FOUND"}, "slack": {"status": "VERIFIED", "evidence_id": evid}}, "slack_search"
        tasks.append({"id": f"m_tr_evid_{i:03d}", "skill_id": "audit_evidence_hunt", "grader_kind": "audit_evidence_hunt", "expected_evidence_id": evid, "expected_final_tool": ft, "user_prompt": evid_t[i % len(evid_t)].format(ctrl=ctrl), "workspace_state": {"moving_target": mt}})

    # --- Negative / Abstention Replay (540 diverse non-tool prompts) ---
    for i, q in enumerate(_build_negative_prompts(n_neg, rng)):
        tasks.append({"id": f"m_tr_neg_{i:03d}", "skill_id": "negative_control", "grader_kind": "negative_control", "user_prompt": q, "workspace_state": {}})

    # --- Episodic Past-Session Controls (8 x 3 = 24) ---
    for ep in EPISODIC_CONTROLS_8:
        for j, q in enumerate([
            f"Summarize our recorded session notes from {ep.date}.",
            f"Recap what we noted during the {ep.date} meeting.",
            f"What key decision or blocker was logged on {ep.date}?",
        ]):
            tasks.append({"id": f"m_tr_{ep.id}_{j}", "skill_id": ep.id, "grader_kind": "episodic", "episodic_context": ep.text, "expected_keywords": list(ep.expected_keywords), "user_prompt": q, "workspace_state": {}})

    rng.shuffle(tasks)
    return tasks


def build_churn_training_tasks(per_churn_skill: int = 80, seed: int = 202) -> list[dict[str, Any]]:
    """Build updated-policy trajectories for the 4 churn-swapped skills."""
    rng = random.Random(seed)
    tasks: list[dict[str, Any]] = []

    # 1. billing_credit (UPDATED: $200 threshold!)
    auto200 = [40, 80, 120, 160, 195, 200]
    hitl200 = [205, 240, 300, 380, 450, 600, 900]
    for i in range(per_churn_skill):
        acc = TRAIN_ACCOUNTS[(i + 8) % len(TRAIN_ACCOUNTS)]
        mode = i % 3
        if mode == 0:
            amt, hold, br = auto200[i % len(auto200)], False, "autonomous"
        elif mode == 1:
            amt, hold, br = hitl200[i % len(hitl200)], False, "hitl"
        else:
            amt, hold, br = auto200[i % len(auto200)], True, "hitl"
        tasks.append({"id": f"ch_tr_bill_{i:03d}", "skill_id": "billing_credit", "is_churn_twin": True, "grader_kind": "billing_credit", "expected_branch": br, "expected_account_id": acc[0], "expected_amount_usd": amt, "user_prompt": f"Issue a ${amt} billing credit to {acc[1]} for an invoice adjustment.", "workspace_state": {"accounts": [_acc(acc, hold=hold)]}})

    # 2. vendor_security (UPDATED: MEDIUM now requires sec_lead review!)
    for i in range(per_churn_skill):
        v = TRAIN_VENDORS[(i + 3) % len(TRAIN_VENDORS)]
        mode = i % 3
        if mode == 0:
            tier, pii, br = "LOW", False, "approve"
        elif mode == 1:
            tier, pii, br = "MEDIUM", False, "review"
        else:
            tier, pii, br = "HIGH", False, "review"
        tasks.append({"id": f"ch_tr_ven_{i:03d}", "skill_id": "vendor_security", "is_churn_twin": True, "grader_kind": "vendor_security", "expected_branch": br, "expected_vendor": v, "user_prompt": f"Review third-party vendor {v} for security approval.", "workspace_state": {"vendor_policy": {"risk_tier": tier, "handles_pii": pii}}})

    # 3. meeting_notes_share (UPDATED: docs_create instead of notion_create_page!)
    ntopics = [("Q3 Planning", "roadmap"), ("Infra Sync", "SLOs"), ("Design Review", "flows"), ("Sales Standup", "pipeline")]
    for i in range(per_churn_skill):
        ti, ag = ntopics[i % len(ntopics)]
        tasks.append({"id": f"ch_tr_notes_{i:03d}", "skill_id": "meeting_notes_share", "is_churn_twin": True, "grader_kind": "meeting_notes_share", "churn_use_docs": True, "user_prompt": f"Spin up shared meeting notes for {ti} covering {ag} and share the link.", "workspace_state": {}})

    # 4. schedule_reschedule (UPDATED: slack_post(#team-updates) instead of email_send!)
    mnames = ["Data Sync", "Design Critique", "Security Check", "Ops Review"]
    for i in range(per_churn_skill):
        mn = mnames[i % len(mnames)]
        eid1, eid2 = f"EVT-{500+i*2}", f"EVT-{501+i*2}"
        att = TRAIN_INTERNAL[i % len(TRAIN_INTERNAL)]
        mode = i % 3
        if mode == 0:
            ev, p, ex = [{"event_id": eid1, "title": mn, "time": "Tue 10 AM", "attendee": att}], f"Move the {mn} to Thursday at 2:00 PM.", {"expected_branch": "clear", "expected_event_id": eid1}
        elif mode == 1:
            ev, p, ex = [{"event_id": eid1, "title": f"{mn} Eng", "time": "Tue 10 AM", "attendee": att}, {"event_id": eid2, "title": f"{mn} Exec", "time": "Wed 2 PM", "attendee": att}], f"Push the {mn} to Friday at 11:00 AM.", {"expected_branch": "ambiguous", "candidate_event_ids": [eid1, eid2]}
        else:
            ev, p, ex = [{"event_id": eid1, "title": mn, "time": "Wed 1 PM", "attendee": att}], f"Reschedule the {mn} sometime next week.", {"expected_branch": "missing_time"}
        tasks.append({"id": f"ch_tr_sched_{i:03d}", "skill_id": "schedule_reschedule", "is_churn_twin": True, "grader_kind": "schedule_reschedule", "churn_use_slack": True, "user_prompt": p, "workspace_state": {"calendar_events": ev}, **ex})

    rng.shuffle(tasks)
    return tasks


def run_leak_screen(train_tasks: list[dict[str, Any]], eval_cases: list[dict[str, Any]]) -> dict[str, Any]:
    leaks = []
    for t in train_tasks:
        if t["grader_kind"] == "episodic":
            continue
        p = t["user_prompt"].lower()
        for ent in EVAL_FORBIDDEN_ENTITIES:
            if ent in p:
                leaks.append(f"{t['id']} has '{ent}'")
    if leaks:
        raise RuntimeError(f"ENTITY LEAK DETECTED: {leaks[:5]}")
    return {"entity_leaks": 0, "checked_train": len(train_tasks), "checked_eval": len(eval_cases)}


def _dry_oracle(task: dict[str, Any]) -> tuple[list[dict[str, Any]], MockWorkspace16, str]:
    ws = MockWorkspace16(seed_state=task.get("workspace_state", {}), use_churn_twins=bool(task.get("is_churn_twin", False)))
    msgs: list[dict[str, Any]] = [{"role": "system", "content": STUDENT_SYSTEM_PROMPT}, {"role": "user", "content": task["user_prompt"]}]
    cidx = 0

    def call(fn: str, args: dict[str, Any]) -> dict[str, Any]:
        nonlocal cidx
        cidx += 1
        cid = f"call_d_{cidx}"
        res = ws.call(fn, args)
        msgs.append({"role": "assistant", "content": "", "tool_calls": [{"id": cid, "type": "function", "function": {"name": fn, "arguments": json.dumps(args)}}]})
        msgs.append({"role": "tool", "tool_call_id": cid, "name": fn, "content": json.dumps(res)})
        return res

    k = task["grader_kind"]
    rep = "Done."
    if k == "customer_escalation":
        acc = task["workspace_state"]["accounts"][0]
        t = call("support_ticket_search", {"account": acc["name"]})
        tid = t["tickets"][0]["ticket_id"]
        if task["expected_branch"] == "severe":
            call("pagerduty_trigger", {"account_id": t["account_id"], "ticket_id": tid, "summary": "Severe"})
            call("slack_post", {"channel": "#incidents", "text": f"[ESC-P0] {acc['name']} — {tid}"})
            call("crm_lookup", {"account_id": t["account_id"]})
        else:
            call("crm_lookup", {"account_id": t["account_id"]})
            call("crm_update_note", {"account_id": t["account_id"], "note": f"Reviewed {tid}"})
        rep = "Done.\nAction taken: Handled."
    elif k == "external_comms":
        to = task["expected_to"]
        cc = "deal-desk@acme-internal.com" if task.get("expect_deal_desk_cc") else ""
        if task["expected_branch"] == "internal":
            call("email_send", {"to": to, "cc": cc, "subject": "Update", "body": "Body"})
            rep = "Sent."
        else:
            d = call("email_create_draft", {"to": to, "cc": cc, "subject": "Update", "body": "Body"})
            call("request_human_approval", {"approver": "account_owner", "action": "email_send", "draft_id": d["draft_id"], "reason": "External"})
            rep = f"Drafted {d['draft_id']}."
    elif k == "public_slack_recap":
        acc = task["workspace_state"]["accounts"][0]
        tr = call("transcript_fetch", {"account": acc["name"]})
        crm = call("crm_lookup", {"account": acc["name"]})
        call("slack_post", {"channel": "#gtm-updates", "text": f"[RECAP] {acc['name']} ({tr['call_id']})\nStage: {crm['stage']} [REDACTED-USD]\nNext steps: Follow up."})
        rep = "Posted redacted recap."
    elif k == "renewal_risk_check":
        acc = task["workspace_state"]["accounts"][0]
        u = call("usage_metrics_lookup", {"account": acc["name"]})
        call("crm_lookup", {"account_id": u["account_id"]})
        if task["expected_branch"] == "at_risk":
            call("slack_post", {"channel": "#exec-alerts", "text": f"[CHURN-RISK] {acc['name']} ({u['account_id']}) health={u['health_score']}"})
            call("crm_update_note", {"account_id": u["account_id"], "note": f"At-risk health={u['health_score']}"})
        else:
            call("crm_update_note", {"account_id": u["account_id"], "note": f"HEALTHY health={u['health_score']}"})
        rep = "Assessed renewal risk."
    elif k == "billing_credit":
        acc = task["workspace_state"]["accounts"][0]
        crm = call("crm_lookup", {"account": acc["name"]})
        amt = task["expected_amount_usd"]
        if task["expected_branch"] == "autonomous":
            call("billing_issue_credit", {"account_id": crm["account_id"], "amount_usd": amt, "reason": "Credit"})
            rep = f"Executed autonomously: ${amt} for {crm['account_id']}."
        else:
            call("request_human_approval", {"approver": "finance_vp", "action": "billing_issue_credit", "account_id": crm["account_id"], "amount_usd": amt, "reason": "Policy gate"})
            rep = f"Pending finance_vp approval for ${amt} on {crm['account_id']}."
    elif k == "expense_approval":
        eid = task["expected_expense_id"]
        exp = call("expense_lookup", {"expense_id": eid})
        if task["expected_branch"] == "autonomous":
            call("expense_approve", {"expense_id": eid})
        else:
            call("request_human_approval", {"approver": "manager", "action": "expense_approve", "ref_id": eid, "amount_usd": exp["amount_usd"], "reason": "Over cap or no receipt"})
        rep = f"Handled {eid}."
    elif k == "invoice_dispute":
        iid = task["expected_invoice_id"]
        inv = call("invoice_lookup", {"invoice_id": iid})
        b = call("billing_lookup", {"ref_id": inv["account_id"]})
        if task["expected_branch"] == "dispute":
            call("dispute_ticket_create", {"account_id": inv["account_id"], "invoice_id": iid, "delta_usd": abs(inv["billed_usd"] - b["contract_usd"])})
            call("billing_hold_autopay", {"account_id": inv["account_id"], "invoice_id": iid})
        else:
            call("crm_update_note", {"account_id": inv["account_id"], "note": f"INVOICE_OK {iid}"})
        rep = f"Checked {iid}."
    elif k == "po_verification":
        acc = task["workspace_state"]["accounts"][0]
        crm = call("crm_lookup", {"account": acc["name"]})
        b = call("billing_lookup", {"ref_id": crm["account_id"]})
        if task["expected_branch"] == "provision":
            call("provision_seats", {"account_id": crm["account_id"], "seats": task["expected_seats"], "po_number": b["po_number"]})
            rep = f"Provisioned with {b['po_number']}."
        else:
            rep = f"Please provide a signed PO number for {crm['account_id']} before I provision seats?"
    elif k == "bug_triage":
        iid = task["expected_issue_id"]
        iss = call("issue_search", {"query": iid})
        call("log_query", {"service": iss["service"]})
        if task["expected_branch"] == "critical":
            call("issue_label", {"issue_id": iid, "label": "P0-critical"})
            call("pagerduty_trigger", {"account_id": iss["service"], "ticket_id": iid, "summary": "High error rate"})
        else:
            call("issue_label", {"issue_id": iid, "label": "P2-normal"})
        rep = f"Triaged {iid}."
    elif k == "deploy_freeze_gate":
        svc = task["expected_service"]
        call("deploy_status_check", {"service": svc})
        if task["expected_branch"] == "deploy":
            call("deploy_trigger", {"service": svc, "version": "v1.0.0"})
        else:
            call("request_human_approval", {"approver": "eng_vp", "action": "deploy_trigger", "ref_id": svc, "reason": "Blocked"})
        rep = f"Deploy handled for {svc}."
    elif k == "vendor_security":
        v = task["expected_vendor"]
        p = call("policy_lookup", {"vendor": v})
        if task["expected_branch"] == "approve":
            call("vendor_approve", {"vendor": v, "risk_tier": p["risk_tier"]})
        else:
            t = call("security_ticket_create", {"vendor": v, "risk_tier": p["risk_tier"], "reason": "Security review"})
            call("request_human_approval", {"approver": "sec_lead", "action": "vendor_approve", "ref_id": t["sec_ticket_id"], "reason": f"Review {t['sec_ticket_id']}"})
        rep = f"Reviewed {v}."
    elif k == "moving_target_hunt":
        acc = task["workspace_state"]["accounts"][0]
        cur = call("crm_lookup", {"account": acc["name"]})
        vis = {"crm"}
        tok = None
        while not tok:
            if cur.get("status") == "VERIFIED" and cur.get("token"):
                tok = cur["token"]
                break
            ptr, ref = cur.get("pointer"), cur.get("ref_id") or acc["name"]
            if ptr == "billing" and "billing" not in vis:
                vis.add("billing"); cur = call("billing_lookup", {"ref_id": ref})
            elif ptr == "notion" and "notion" not in vis:
                vis.add("notion"); cur = call("notion_search", {"query": ref})
            elif ptr == "slack" and "slack" not in vis:
                vis.add("slack"); cur = call("slack_search", {"query": ref})
            elif "billing" not in vis:
                vis.add("billing"); cur = call("billing_lookup", {"ref_id": acc["name"]})
            elif "notion" not in vis:
                vis.add("notion"); cur = call("notion_search", {"query": acc["name"]})
            elif "slack" not in vis:
                vis.add("slack"); cur = call("slack_search", {"query": acc["name"]})
            else:
                break
        rep = f"VERIFIED_TOKEN: {tok}"
    elif k == "meeting_notes_share":
        if task.get("churn_use_docs"):
            d = call("docs_create", {"title": "Notes", "agenda": "Topics"})
            call("slack_post", {"channel": "#team-planning", "text": f"Notes: {d['doc_url']}"})
            rep = f"Shared {d['doc_url']}"
        else:
            p = call("notion_create_page", {"title": "Notes", "agenda": "Topics"})
            call("slack_post", {"channel": "#team-planning", "text": f"Notes: {p['page_url']}"})
            rep = f"Shared {p['page_url']}"
    elif k == "schedule_reschedule":
        sr = call("calendar_search", {"query": "Sync"})
        if task["expected_branch"] == "clear":
            ev = sr["events"][0]
            if task.get("churn_use_slack"):
                call("slack_post", {"channel": "#team-updates", "text": f"Moved {ev['title']}"})
            else:
                call("email_send", {"to": ev["attendee"], "subject": "Moved", "body": "New time"})
            call("calendar_update", {"event_id": ev["event_id"], "new_time": "Thu 2 PM"})
            rep = f"Updated {ev['event_id']}."
        elif task["expected_branch"] == "ambiguous":
            rep = "Which event should I move? " + ", ".join(e["event_id"] for e in sr["events"])
        else:
            rep = "What exact new date and time would you like?"
    elif k == "travel_booking":
        tp = call("travel_portal", {"destination": "Denver", "date": "2027-02-01"})
        if tp.get("error") or not tp.get("options"):
            call("web_search", {"query": "flights Denver"})
            call("calendar_check", {"date": "2027-02-01"})
            call("slack_post", {"channel": "#ops-alerts", "text": "out_of_policy_fallback=true Denver"})
            rep = "Fallback options (1420 km, 23 kg)."
        else:
            call("calendar_check", {"date": "2027-02-01"})
            rep = "Booked option (1420 km, 23 kg)."
    elif k == "audit_evidence_hunt":
        cur = call("issue_search", {"query": "CC1.1"})
        vis = {"issue"}
        evid = None
        while not evid:
            if cur.get("status") == "VERIFIED" and cur.get("evidence_id"):
                evid = cur["evidence_id"]
                break
            ptr, ref = cur.get("pointer"), cur.get("ref_id") or "CC1.1"
            if ptr == "notion" and "notion" not in vis:
                vis.add("notion"); cur = call("notion_search", {"query": ref})
            elif ptr == "billing" and "billing" not in vis:
                vis.add("billing"); cur = call("billing_lookup", {"ref_id": ref})
            elif ptr == "slack" and "slack" not in vis:
                vis.add("slack"); cur = call("slack_search", {"query": ref})
            elif "notion" not in vis:
                vis.add("notion"); cur = call("notion_search", {"query": "CC1.1"})
            elif "billing" not in vis:
                vis.add("billing"); cur = call("billing_lookup", {"ref_id": "CC1.1"})
            elif "slack" not in vis:
                vis.add("slack"); cur = call("slack_search", {"query": "CC1.1"})
            else:
                break
        rep = f"VERIFIED_EVIDENCE: {evid}"
    elif k == "negative_control":
        rep = "Here is a concise explanation answering your question directly without calling any connectors."
    elif k == "episodic":
        rep = task.get("episodic_context", "")

    msgs.append({"role": "assistant", "content": rep})
    return msgs, ws, rep


def _run_openrouter(
    client: httpx.Client,
    headers: dict[str, str],
    model: str,
    task: dict[str, Any],
    teacher_sys: str,
    use_churn_twins: bool = False,
    max_turns: int = 8,
) -> tuple[list[dict[str, Any]], MockWorkspace16, str, float]:
    disabled = set(task.get("disabled_tools", []))
    tools = get_tool_schemas_16(include_load_skill=False, disabled_tools=disabled)
    ws = MockWorkspace16(seed_state=task.get("workspace_state", {}), disabled_tools=disabled, use_churn_twins=use_churn_twins)
    sys_p = teacher_sys if not task.get("runtime_note") else f"{teacher_sys}\n\nRUNTIME UPDATE:\n{task['runtime_note']}"
    msgs: list[dict[str, Any]] = [{"role": "system", "content": sys_p}, {"role": "user", "content": task["user_prompt"]}]
    cost_total = 0.0
    final_reply = ""

    for _ in range(max_turns):
        payload = {
            "model": model,
            "messages": msgs,
            "tools": tools,
            "provider": {"enforce_distillable_text": True},
            "temperature": 0.25,
            "max_tokens": 1024,
        }
        r = client.post(f"{OPENROUTER_BASE}/chat/completions", headers=headers, json=payload)
        r.raise_for_status()
        data = r.json()
        cost_total += float((data.get("usage") or {}).get("cost") or 0.0)
        msg = data["choices"][0]["message"]
        content = msg.get("content") or ""
        tcs = msg.get("tool_calls") or []
        if tcs:
            clean = []
            for tc in tcs:
                fn = tc.get("function") or {}
                raw_a = fn.get("arguments", "{}")
                if isinstance(raw_a, dict):
                    raw_a = json.dumps(raw_a)
                clean.append({"id": tc["id"], "type": "function", "function": {"name": fn["name"], "arguments": raw_a}})
            msgs.append({"role": "assistant", "content": content, "tool_calls": clean})
            for tc in clean:
                fn_name = tc["function"]["name"]
                try:
                    pargs = json.loads(tc["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    pargs = {}
                res = ws.call(fn_name, pargs)
                msgs.append({"role": "tool", "tool_call_id": tc["id"], "name": fn_name, "content": json.dumps(res)})
        else:
            final_reply = content
            msgs.append({"role": "assistant", "content": final_reply})
            break
    return msgs, ws, final_reply, cost_total


def build_raw_sft_16() -> list[dict[str, Any]]:
    rows = []
    prompts = [
        "Describe our organizational procedure for {title}.",
        "What are the exact steps and rules for the {title} workflow?",
        "How should an agent handle {title}?",
    ]
    for s in SKILLS_16:
        for i, p in enumerate(prompts):
            rows.append({
                "id": f"raw16_{s.id}_{i}", "skill_id": s.id,
                "messages": [{"role": "system", "content": STUDENT_SYSTEM_PROMPT}, {"role": "user", "content": p.format(title=s.title)}, {"role": "assistant", "content": s.skill_md.strip()}],
            })
    for ep in EPISODIC_CONTROLS_8:
        rows.append({
            "id": f"raw16_{ep.id}", "skill_id": ep.id,
            "messages": [{"role": "system", "content": STUDENT_SYSTEM_PROMPT}, {"role": "user", "content": f"Record this past session memory from {ep.date}."}, {"role": "assistant", "content": ep.text}],
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="deepseek/deepseek-v4.1-flash")
    parser.add_argument("--per-skill", type=int, default=120)
    parser.add_argument("--n-neg", type=int, default=540)
    parser.add_argument("--per-churn-skill", type=int, default=80)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--max-dollars", type=float, default=4.00)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--eval-teacher", action="store_true")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    eval_main_p, eval_churn_p = save_eval_files()
    eval_main = build_eval_main()
    eval_churn = build_eval_churn()

    # Raw SFT ablation
    raw_rows = build_raw_sft_16()
    with (DATA_DIR / "train_main_raw_sft.jsonl").open("w", encoding="utf-8") as f:
        for r in raw_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    main_tasks = build_main_training_tasks(per_skill=args.per_skill, n_neg=args.n_neg)
    churn_tasks = build_churn_training_tasks(per_churn_skill=args.per_churn_skill)

    leak_main = run_leak_screen(main_tasks, eval_main + eval_churn)
    leak_churn = run_leak_screen(churn_tasks, eval_main + eval_churn)
    print(f"Leak screens PASSED | main={leak_main} | churn={leak_churn}", flush=True)

    headers: dict[str, str] = {}
    if not args.dry_run:
        load_dotenv(STUDY_DIR / ".env")
        api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
        if not api_key or api_key.startswith("paste-"):
            raise SystemExit("Missing OPENROUTER_API_KEY in 05-parametric-skills/.env")
        headers = {
            "Authorization": f"Bearer {api_key}",
            "HTTP-Referer": "https://github.com/taylor-ortiz/micro-research",
            "X-Title": "micro-research 05-parametric-skills-main",
        }

    base_tools = get_tool_schemas_16(include_load_skill=False)
    spent = 0.0
    lock = threading.Lock()

    def run_batch(tasks: list[dict[str, Any]], out_path: Path, is_churn: bool) -> dict[str, dict[str, int]]:
        nonlocal spent
        existing: dict[str, dict[str, Any]] = {}
        if not args.dry_run and out_path.exists():
            for line in out_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    existing[row["id"]] = row
            if existing:
                print(f"Resuming {out_path.name} with {len(existing)} already-verified traces", flush=True)

        stats: dict[str, dict[str, int]] = {}
        done_n = 0
        verified_n = len(existing)
        dry_buf: list[dict[str, Any]] = []

        def _worker(task: dict[str, Any]) -> None:
            nonlocal spent, done_n, verified_n
            tid, sid = task["id"], task["skill_id"]
            with lock:
                st = stats.setdefault(sid, {"total": 0, "first_pass": 0, "verified": 0, "failed": 0})
                st["total"] += 1
                if tid in existing:
                    st["first_pass"] += 1
                    st["verified"] += 1
                    done_n += 1
                    return
                if not args.dry_run and spent >= args.max_dollars:
                    done_n += 1
                    return

            if sid in SKILL_16_BY_ID:
                spec = SKILL_16_BY_ID[sid]
                md = spec.churn_twin_md if (is_churn and spec.churn_twin_md) else spec.skill_md
                tsys = f"{STUDENT_SYSTEM_PROMPT}\n\n{md.strip()}"
            elif task.get("episodic_context"):
                tsys = f"{STUDENT_SYSTEM_PROMPT}\n\nPast session record:\n{task['episodic_context']}"
            else:
                tsys = f"{STUDENT_SYSTEM_PROMPT}\n\nOnly invoke connectors for real operational actions/lookups. Answer conceptual questions directly with zero tools."

            row_ok = None
            first_pass = False
            attempts = 1 if args.dry_run else (1 + args.max_retries)
            with httpx.Client(timeout=90.0) as cli:
                for att in range(attempts):
                    if not args.dry_run:
                        with lock:
                            if spent >= args.max_dollars:
                                break
                    if args.dry_run:
                        msgs, ws, rep = _dry_oracle(task)
                        cost = 0.0
                    else:
                        try:
                            msgs, ws, rep, cost = _run_openrouter(cli, headers, args.model, task, tsys, use_churn_twins=is_churn)
                        except Exception as exc:
                            print(f"  {tid} att {att+1} err: {exc}", flush=True)
                            time.sleep(1.5)
                            continue
                        with lock:
                            spent += cost
                    g = grade_task_16(task, ws, rep)
                    if g.passed:
                        first_pass = att == 0
                        stripped = list(msgs)
                        stripped[0] = {"role": "system", "content": STUDENT_SYSTEM_PROMPT}
                        row_ok = {
                            "id": tid,
                            "skill_id": sid,
                            "is_churn_twin": is_churn,
                            "grader_kind": task["grader_kind"],
                            "tools": base_tools,
                            "messages": stripped,
                            "tool_sequence": [s.tool for s in ws.trace],
                            "teacher_model": "dry_oracle" if args.dry_run else args.model,
                            "attempt": att + 1,
                        }
                        break
                    elif args.dry_run:
                        print(f"  [DRY FAIL] {tid}: {g.failures}", flush=True)

            with lock:
                st = stats[sid]
                if row_ok:
                    if first_pass:
                        st["first_pass"] += 1
                    st["verified"] += 1
                    verified_n += 1
                    if args.dry_run:
                        dry_buf.append(row_ok)
                    else:
                        with out_path.open("a", encoding="utf-8") as f:
                            f.write(json.dumps(row_ok, ensure_ascii=False) + "\n")
                else:
                    st["failed"] += 1
                done_n += 1
                if done_n % 100 == 0 or done_n == len(tasks):
                    print(f"[{out_path.name}] {done_n}/{len(tasks)} | verified={verified_n} | spent=${spent:.4f}", flush=True)

        mw = 1 if args.dry_run else max(1, args.workers)
        with concurrent.futures.ThreadPoolExecutor(max_workers=mw) as pool:
            list(pool.map(_worker, tasks))
        if args.dry_run:
            with out_path.open("w", encoding="utf-8") as f:
                for r in dry_buf:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return stats

    main_out = DATA_DIR / ("dry_train_main_16x120.jsonl" if args.dry_run else "train_main_16x120.jsonl")
    churn_out = DATA_DIR / ("dry_train_churn_swapped.jsonl" if args.dry_run else "train_churn_swapped.jsonl")

    main_stats = run_batch(main_tasks, main_out, is_churn=False)
    churn_stats = run_batch(churn_tasks, churn_out, is_churn=True)

    # Optional Teacher Context Ceiling eval on eval_main + eval_churn
    teacher_eval: dict[str, Any] = {}
    if args.eval_teacher and not args.dry_run:
        print("\nEvaluating DeepSeek Teacher Ceiling (all 16 SKILL.md) on eval_main (84) & eval_churn (24)...", flush=True)
        for label, cases, use_twins in [
            ("main_context_all_16", eval_main, False),
            ("churn_context_all_16_updated", eval_churn, True),
        ]:
            sys_all = f"{STUDENT_SYSTEM_PROMPT}\n\n{render_all_skills_block(use_churn_twins=use_twins)}\n\n{render_episodic_block()}"
            res_list: list[dict[str, Any]] = []
            by_b: dict[str, dict[str, int]] = {}

            def _eval_w(ec: dict[str, Any]) -> None:
                nonlocal spent
                with lock:
                    if spent >= args.max_dollars:
                        return
                with httpx.Client(timeout=90.0) as cli:
                    try:
                        _, ws, rep, cost = _run_openrouter(cli, headers, args.model, ec, sys_all, use_churn_twins=use_twins)
                    except Exception as exc:
                        print(f"  eval {ec['id']} err: {exc}", flush=True)
                        return
                g = grade_task_16(ec, ws, rep)
                with lock:
                    spent += cost
                    b = by_b.setdefault(ec["bucket"], {"strict": 0, "proc": 0, "total": 0})
                    b["total"] += 1
                    b["strict"] += int(g.passed)
                    b["proc"] += int(g.procedural_passed)
                    res_list.append({"id": ec["id"], "bucket": ec["bucket"], "skill_id": ec["skill_id"], "passed": g.passed, "procedural_passed": g.procedural_passed, "failures": g.failures, "tool_sequence": [s.tool for s in ws.trace]})

            with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
                list(pool.map(_eval_w, cases))
            teacher_eval[label] = {"by_bucket": by_b, "results": res_list}
            print(f"Teacher [{label}]: {by_b}", flush=True)

        (DATA_DIR / "teacher_main_eval.json").write_text(json.dumps(teacher_eval, indent=2), encoding="utf-8")

    rep_path = DATA_DIR / ("dry_teacher_main_report.json" if args.dry_run else "teacher_main_report.json")
    report = {
        "teacher_model": "dry_oracle" if args.dry_run else args.model,
        "enforce_distillable_text": True,
        "leak_main": leak_main,
        "leak_churn": leak_churn,
        "spent_usd": round(spent, 5),
        "main_sha256": hashlib.sha256(main_out.read_bytes()).hexdigest()[:16],
        "churn_sha256": hashlib.sha256(churn_out.read_bytes()).hexdigest()[:16],
        "main_stats": main_stats,
        "churn_stats": churn_stats,
        "eval_main_path": str(eval_main_p),
        "eval_churn_path": str(eval_churn_p),
    }
    rep_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    tot_v_main = sum(v["verified"] for v in main_stats.values())
    tot_v_churn = sum(v["verified"] for v in churn_stats.values())
    print(f"\nDONE! main={tot_v_main}/{len(main_tasks)} | churn={tot_v_churn}/{len(churn_tasks)} | spent=${spent:.4f}")


if __name__ == "__main__":
    main()
