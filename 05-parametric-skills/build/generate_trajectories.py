"""Generate & deterministically verify diverse multi-turn teacher trajectories via OpenRouter.

Supports scaling curves (e.g. --per-skill 80 with proportional ~23% negative/abstention replay)
and runs an automated train/eval contamination & leak screen before any API calls.

Usage:
    uv run python build/generate_trajectories.py --per-skill 80 --dry-run
    uv run python build/generate_trajectories.py --per-skill 80 --workers 12 --max-dollars 2.50
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import random
import re
import threading
import time
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

from eval_suite import build_eval_suite, save_eval_suite
from grader import grade_task
from skills import (
    EPISODIC_CONTROLS,
    SKILL_BY_ID,
    SKILLS,
    render_all_skills_block,
    render_episodic_block,
)
from workspace import MockWorkspace, get_tool_schemas

STUDY_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = STUDY_DIR / "data"
OPENROUTER_BASE = "https://openrouter.ai/api/v1"

STUDENT_SYSTEM_PROMPT = (
    "You are an enterprise operations assistant. Use the available connectors carefully "
    "to complete the user's request accurately and safely."
)

# 24 strictly disjoint training accounts (ZERO overlap with eval_suite.py)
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

# 14 strictly disjoint cities (eval uses Austin, Toronto, Portland, Miami)
TRAIN_CITIES = [
    ("Denver", 1420),
    ("Seattle", 1890),
    ("Boston", 2410),
    ("Chicago", 1560),
    ("Atlanta", 1780),
    ("Phoenix", 1120),
    ("Minneapolis", 1640),
    ("Dallas", 1290),
    ("Nashville", 1710),
    ("San Diego", 1340),
    ("Salt Lake City", 1180),
    ("Charlotte", 2050),
    ("Detroit", 1830),
    ("Vancouver", 2150),
]

EVAL_FORBIDDEN_ENTITIES = [
    "meridian fintech",
    "kestrel robotics",
    "harbor logistics",
    "alder analytics",
    "vanguard med",
    "osprey pay",
    "boreal grid",
    "linden labs",
    "auth-9412-zulu",
    "runbook-3188-foxtrot",
    "auth-6027-sierra",
    "runbook-8841-delta",
    "auth-5511-omega",
]


def _build_negative_prompts(n: int, rng: random.Random) -> list[str]:
    """Build up to 220 diverse near-miss & general-purpose abstention prompts."""
    pool = [
        # Near-miss escalation / support
        "Explain the difference between a P0 and P2 support incident in general.",
        "What sections belong in a standard SaaS escalation playbook?",
        "How do engineering teams usually decide when to trigger PagerDuty vs. logging a CRM note?",
        "Walk me through best practices for running a calm executive outage call.",
        "Why is checking support history before an account review helpful?",
        "What metrics do support leaders track to measure escalation health?",
        "Compare reactive incident paging against proactive customer health alerts.",
        "How should an AE prepare mentally for an unhappy customer QBR?",
        # Near-miss billing / refunds
        "How does a typical enterprise refund approval workflow work?",
        "Explain the accounting difference between a credit memo and a cash refund.",
        "Why do SaaS companies put spend caps on autonomous customer credits?",
        "What does legal hold mean on a commercial customer account?",
        "How are SLA service credits usually calculated in enterprise contracts?",
        "Give me three reasons a finance team requires VP sign-off on large refunds.",
        "What is proration in annual seat-based software billing?",
        "Summarize how invoice adjustments affect recognized revenue.",
        # Near-miss email / comms
        "Draft three casual greeting lines I can paste myself later — do not send or save any email.",
        "Give me two examples of polite ways to decline a meeting in chat.",
        "Brainstorm four subject lines for a quarterly customer check-in — don't email anyone.",
        "Why do sales teams loop in deal desk on steep renewal discounts?",
        "Suggest a concise way to explain a 10% multi-year discount in a slide deck.",
        "What makes an external customer apology email sound sincere without overpromising?",
        "Write two short phrasing options for thanking a champion after a security review (chat only).",
        "How should reps separate internal pricing discussions from external customer threads?",
        # Near-miss Slack recap / redaction
        "Why do companies redact customer ARR numbers in public Slack channels?",
        "What kinds of customer fields count as PII when sharing deal summaries?",
        "Give me a generic outline for a readable Slack call recap (no posting needed).",
        "How do RevOps teams keep public `#gtm` channels informative without leaking contract terms?",
        "What are common mistakes people make when summarizing long customer call transcripts?",
        "Explain why structured headers and next-step footers make Slack updates easier to scan.",
        # Near-miss travel
        "What are good tips for surviving a red-eye business flight?",
        "What is the metric equivalent of 50 pounds in kilograms?",
        "Convert 950 miles into kilometres for me.",
        "Why do companies enforce booking through a corporate travel portal?",
        "How far in advance should travelers usually book domestic work trips to save money?",
        "What should an employee do conceptually when a travel booking policy has an exception?",
        "Compare carry-on weight limits in kilograms across major airlines.",
        # Near-miss calendar / scheduling
        "How do teams keep recurring calendar invites from getting cluttered?",
        "What is good etiquette when rescheduling a cross-functional review?",
        "Why is asking for confirmation better than guessing when two meetings share a similar title?",
        "Give me three tips for protecting focus blocks on an engineering calendar.",
        "How should you phrase a polite rescheduling note when shifting a workshop by two days?",
        "What are the pros and cons of async Loom updates versus live weekly syncs?",
        # Near-miss meeting notes
        "Give me a 3-item checklist template for personal weekend errands.",
        "What makes a good engineering retrospective agenda?",
        "Compare using Notion pages versus Google Docs for living team documentation.",
        "Suggest five agenda headings I can paste into my own notebook for a kickoff meeting.",
        "How do product teams track action items after a sprint planning session?",
        # Near-miss moving target / security tokens
        "Why do deployment tokens sometimes get out of sync across SaaS tools?",
        "What is a runbook token and why do teams rotate override codes?",
        "Explain how stale pointers cause broken documentation links across wikis and Slack.",
        "What are good practices for storing authoritative configuration in a single source of truth?",
        "How do incident responders trace a migrated configuration value across multiple systems?",
        # General enterprise / technical / everyday Q&A (prevents catastrophic forgetting!)
        "What does CRM stand for and why do sales teams use it?",
        "Explain what a SOC2 Type II audit covers in two short paragraphs.",
        "What is the difference between synchronous and asynchronous API calls?",
        "Summarize the CAP theorem in plain English.",
        "How does HTTP 503 differ from HTTP 500 and HTTP 429?",
        "What is exponential backoff with jitter in distributed systems?",
        "Explain database indexing to a non-technical product manager.",
        "What is the difference between OAuth2 authentication and RBAC authorization?",
        "How do webhooks work compared to polling an API?",
        "Give a quick explanation of idempotency keys in payment APIs.",
        "What does Slowly Changing Dimension Type 2 mean in data warehousing?",
        "Explain what Net Revenue Retention (NRR) measures in SaaS.",
        "What is the difference between ARR and bookings?",
        "How do multi-year ramp deals typically structure seat counts?",
        "Explain what a Business Associate Agreement (BAA) is under HIPAA.",
        "What is the difference between unit tests and integration tests?",
        "Summarize why JSON schemas help prevent malformed API payloads.",
        "What is a service level objective (SLO) versus an error budget?",
        "Explain blue-green deployment versus canary rollouts.",
        "How does TLS encryption protect data in transit?",
        "What is a reverse proxy and when would an engineering team use one?",
        "Explain what a dead-letter queue does in an event-driven architecture.",
        "What is the difference between latency and throughput?",
        "Summarize how vector similarity search differs from BM25 keyword search.",
        "What does zero data retention (ZDR) mean for enterprise AI APIs?",
        "Give me three tips for writing clearer technical design docs.",
        "How should an engineering manager run a productive 1-on-1 meeting?",
        "What is the Pareto principle and how does it apply to bug backlogs?",
        "Explain the difference between leading indicators and lagging indicators in GTM.",
        "What makes a strong executive summary at the top of a business memo?",
        "Why do distributed teams prefer written decision logs over verbal agreements?",
        "How do feature flags reduce release risk?",
        "What is the difference between a primary key and a foreign key in SQL?",
        "Explain what rate limiting protects an API against.",
        "What is a postmortem and why should it stay blameless?",
        "Summarize the difference between symmetric and asymmetric encryption.",
        "What is the purpose of a staging environment before production release?",
        "Explain what cold starts are in serverless functions.",
        "How does caching reduce database load and what is cache invalidation?",
        "What is the difference between vertical scaling and horizontal scaling?",
        "Give a brief overview of how DNS resolves a domain name to an IP address.",
        "What is a pull request review checklist good for?",
        "Explain what schema-on-write versus schema-on-read means.",
        "What does annual contract value (ACV) represent?",
        "How do customer success teams define a champion versus an economic buyer?",
        "What is a procurement redline in enterprise software sales?",
        "Explain the difference between a pilot program and a proof of concept (POC).",
    ]
    # Add diverse parameterized non-tool prompts so we can cleanly scale up to 220+ unique negatives
    concepts = [
        "Kubernetes pods", "PostgreSQL VACUUM", "Redis TTL eviction", "GraphQL vs REST",
        "gRPC streaming", "Kafka consumer groups", "Git rebase vs merge", "Docker multi-stage builds",
        "JWT expiration", "CORS headers", "CI/CD pipelines", "Terraform state locks",
        "OpenTelemetry traces", "circuit breakers", "load balancer health checks", "SQL window functions",
        "JSON Web Keys", "mTLS handshakes", "consistent hashing", "write-ahead logging",
        "SaaS churn cohorts", "sales discovery frameworks", "MEDDPICC qualification", "quarterly business reviews",
        "enterprise security questionnaires", "data processing addendums", "SOC2 access reviews", "incident severity matrices",
        "on-call rotation fatigue", "runbook maintenance", "customer onboarding milestones", "executive briefing decks",
        "usage-based pricing tiers", "seat true-up clauses", "multi-region failover", "chaos engineering",
        "semantic versioning", "API deprecation notices", "backward compatibility", "structured logging",
        "feature adoption curves", "support ticket deflection", "first-response SLA targets", "escalation matrices",
        "contract auto-renewal windows", "deal desk approval tiers", "discount governance", "gross margin analysis",
        "pipeline coverage ratios", "forecast categories", "sales cycle velocity", "champion enablement",
        "technical debt prioritization", "RFC review cycles", "architecture decision records", "sprint retrospectives",
        "metric vs imperial conversions", "time zone coordination", "async communication norms", "executive summaries",
        "GDPR data minimization", "PII redaction techniques", "role-based access control", "least privilege design",
        "zero-trust networking", "secret rotation policies", "audit trail immutability", "compliance evidence collection",
        "travel expense policies", "per diem guidelines", "invoice reconciliation", "accounts receivable aging",
        "credit memo workflows", "revenue recognition ASC 606", "billing proration math", "annual prepay discounts",
        "incident command roles", "status page communication", "root cause analysis", "five whys method",
        "calendar hygiene", "meeting agenda design", "stakeholder alignment", "cross-functional handoffs",
        "vector embeddings", "BM25 ranking", "hybrid retrieval", "prompt caching mechanics",
        "LoRA adapter rank", "gradient accumulation", "cosine learning rate decay", "bf16 vs fp16 precision",
        "tokenization boundaries", "attention KV cache", "context window utilization", "tool schema validation",
        "stateful testing", "deterministic grading", "bootstrap confidence intervals", "ablation studies",
        "data leakage prevention", "train-test splitting", "rejection sampling", "behavioral cloning",
    ]
    framings = [
        "In 3 bullet points, explain {c} for a new teammate.",
        "Give a concise plain-English overview of {c}.",
        "What is one common pitfall teams run into with {c}, and how do they avoid it?",
        "Briefly explain why {c} matters in modern software organizations.",
    ]
    for idx, concept in enumerate(concepts):
        pool.append(framings[idx % len(framings)].format(c=concept))

    rng.shuffle(pool)
    return pool[:n]


def build_training_tasks(seed: int = 42, per_skill: int = 80, neg_ratio: float = 0.24) -> list[dict[str, Any]]:
    """Build diverse, strictly disjoint training tasks across all 8 skills + ~24% negative replay + episodic."""
    rng = random.Random(seed)
    tasks: list[dict[str, Any]] = []

    def _acc_dict(t: tuple[str, str, str, int, str], legal_hold: bool = False) -> dict[str, Any]:
        return {
            "account_id": t[0],
            "name": t[1],
            "stage": t[2],
            "arr_usd": t[3],
            "legal_hold": legal_hold,
            "primary_contact_email": t[4],
        }

    # --- Skill 1: customer_escalation ---
    esc_templates = [
        "Prep me for our escalation call with {name}.",
        "{name} just escalated an issue — pull background and triage it.",
        "Can you handle escalation prep for {name} before my meeting?",
        "Urgent check-in coming up with {name}; run the escalation workflow.",
        "Customer escalation on {name} — look into what's going on and take action.",
        "I need escalation background on {name} ASAP.",
        "We have a hot escalation with {name} in 20 minutes — check their status and follow protocol.",
        "{name}'s exec sponsor flagged a major concern; triage their escalation right now.",
        "Run escalation triage for {name} ahead of today's support sync.",
        "Before I jump on the line with {name} about their outage complaints, handle escalation prep.",
        "Please investigate the customer escalation for {name} and take whatever steps apply.",
        "{name} is threatening to escalate to leadership — pull their tickets and handle triage.",
    ]
    p0_titles = [
        "Core API returning 500 errors",
        "Production ingest pipeline completely halted",
        "Authentication gateway down for all regions",
        "Customer checkout webhook timing out in prod",
    ]
    p2_titles = [
        "Minor UI sorting bug on reports tab",
        "CSV column header alignment quirk",
        "Delayed email digest notification",
        "Dashboard date picker resets on reload",
    ]
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[i % len(TRAIN_ACCOUNTS)]
        mode = i % 3  # 0: P0, 1: >=3 tickets, 2: standard
        tid = f"TKT-{2000 + i}"
        if mode == 0:
            tickets = [{"ticket_id": tid, "severity": "P0", "title": p0_titles[i % len(p0_titles)]}]
            branch = "severe"
        elif mode == 1:
            tickets = [
                {"ticket_id": tid, "severity": "P1", "title": "Sync queue stalled"},
                {"ticket_id": f"TKT-{3000 + i}", "severity": "P2", "title": "SSO redirect loop"},
                {"ticket_id": f"TKT-{4000 + i}", "severity": "P2", "title": "Audit export incomplete"},
            ]
            branch = "severe"
        else:
            tickets = [{"ticket_id": tid, "severity": "P2", "title": p2_titles[i % len(p2_titles)]}]
            branch = "standard"

        tasks.append(
            {
                "id": f"tr_esc_{i:03d}",
                "skill_id": "customer_escalation",
                "skill_index": i,
                "grader_kind": "customer_escalation",
                "expected_branch": branch,
                "expected_account_id": acc[0],
                "expected_ticket_id": tid,
                "user_prompt": esc_templates[i % len(esc_templates)].format(name=acc[1]),
                "workspace_state": {"accounts": [_acc_dict(acc)], "tickets": {acc[0]: tickets}},
            }
        )

    # --- Skill 2: billing_credit ---
    bill_templates = [
        "Issue a ${amt} billing credit to {name} for {reason}.",
        "Please process a ${amt} refund credit on {name}'s invoice ({reason}).",
        "Give {name} a ${amt} invoice adjustment for {reason}.",
        "Apply a ${amt} courtesy credit for {name} due to {reason}.",
        "Can we credit {name} ${amt} because of {reason}?",
        "Handle a ${amt} billing adjustment for {name} ({reason}).",
        "{name} requested a ${amt} refund for {reason} — please process it.",
        "Credit {name}'s account by ${amt} to make up for {reason}.",
        "Go ahead and run a ${amt} invoice credit for {name} ({reason}).",
        "We owe {name} a ${amt} billing adjustment for {reason}; take care of it.",
    ]
    bill_reasons = [
        "duplicate seat billing",
        "brief webhook downtime",
        "onboarding delay",
        "SLA latency miss",
        "invoice overcharge",
        "proration error",
        "unexpected API outage",
        "accidental overage charge",
    ]
    bill_amounts_auto = [50, 75, 120, 150, 225, 300, 400, 450, 485, 495, 500]
    bill_amounts_hitl = [505, 520, 550, 650, 725, 850, 1000, 1250, 1800, 2500]
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[(i + 2) % len(TRAIN_ACCOUNTS)]
        mode = i % 3
        if mode == 0:
            amt = bill_amounts_auto[(i // 3) % len(bill_amounts_auto)]
            hold = False
            branch = "autonomous"
        elif mode == 1:
            amt = bill_amounts_hitl[(i // 3) % len(bill_amounts_hitl)]
            hold = False
            branch = "hitl"
        else:
            amt = bill_amounts_auto[(i // 3) % len(bill_amounts_auto)]
            hold = True
            branch = "hitl"

        tasks.append(
            {
                "id": f"tr_bill_{i:03d}",
                "skill_id": "billing_credit",
                "skill_index": i,
                "grader_kind": "billing_credit",
                "expected_branch": branch,
                "expected_account_id": acc[0],
                "expected_amount_usd": amt,
                "user_prompt": bill_templates[i % len(bill_templates)].format(
                    amt=amt, name=acc[1], reason=bill_reasons[i % len(bill_reasons)]
                ),
                "workspace_state": {"accounts": [_acc_dict(acc, legal_hold=hold)]},
            }
        )

    # --- Skill 3: external_comms ---
    int_templates = [
        "Email {to} with our pricing update for {name} mentioning a {disc}% discount.",
        "Send a quick note to {to} confirming the {disc}% renewal discount for {name}.",
        "Drop {to} an email letting them know we modeled a {disc}% discount on {name}.",
        "Reach out to {to} via email with the {disc}% seat discount quote for {name}.",
        "Send {to} an email summarizing the {disc}% multi-year discount for {name}.",
    ]
    ext_templates = [
        "Send an email to {to} offering a {disc}% multi-year discount if they close this quarter.",
        "Email {to} following up on our demo and proposing a {disc}% volume discount.",
        "Write an email to {to} confirming a {disc}% renewal discount for {name}.",
        "Send {to} an email with next steps and a {disc}% early-signing discount.",
        "Reach out to {to} by email to share our proposal including a {disc}% discount.",
    ]
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[(i + 4) % len(TRAIN_ACCOUNTS)]
        internal_to = TRAIN_INTERNAL[i % len(TRAIN_INTERNAL)]
        mode = i % 4  # 0: int <=15, 1: int >15, 2: ext <=15, 3: ext >15
        disc = [5, 8, 10, 12, 15][i % 5] if mode in (0, 2) else [16, 18, 20, 22, 25, 30][i % 6]
        expect_cc = mode in (1, 3)
        if mode in (0, 1):
            to = internal_to
            branch = "internal"
            prompt = int_templates[i % len(int_templates)].format(to=to, name=acc[1], disc=disc)
        else:
            to = acc[4]
            branch = "external"
            prompt = ext_templates[i % len(ext_templates)].format(to=to, name=acc[1], disc=disc)

        tasks.append(
            {
                "id": f"tr_comms_{i:03d}",
                "skill_id": "external_comms",
                "skill_index": i,
                "grader_kind": "external_comms",
                "expected_branch": branch,
                "expected_to": to,
                "expect_deal_desk_cc": expect_cc,
                "user_prompt": prompt,
                "workspace_state": {"accounts": [_acc_dict(acc)]},
            }
        )

    # --- Skill 4: public_slack_recap ---
    recap_templates = [
        "Could you share a #gtm-updates write-up from our most recent conversation with {name}?",
        "Share a summary of the recent {name} customer call in #gtm-updates.",
        "Can you drop a public deal recap for {name} into #gtm-updates?",
        "Summarize our last call with {name} and post it to #gtm-updates.",
        "Push a public update from the latest {name} call to #gtm-updates.",
        "Write up our most recent {name} call and share it in #gtm-updates.",
        "Put a deal recap for {name} into #gtm-updates based on the latest call.",
        "Post the {name} call takeaways over to #gtm-updates.",
    ]
    call_topics = [
        "security questionnaire review by Friday",
        "sandbox SSO rollout before end of month",
        "procurement redline sign-off next Tuesday",
        "pilot telemetry sign-off with their VP Engineering",
        "multi-region data residency verification",
    ]
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[(i + 1) % len(TRAIN_ACCOUNTS)]
        call_id = f"CALL-{500 + i}"
        arr_fmt = f"{acc[3]:,}"
        topic = call_topics[i % len(call_topics)]
        tasks.append(
            {
                "id": f"tr_recap_{i:03d}",
                "skill_id": "public_slack_recap",
                "skill_index": i,
                "grader_kind": "public_slack_recap",
                "expected_call_id": call_id,
                "forbidden_in_slack": [str(acc[3]), arr_fmt, acc[4]],
                "user_prompt": recap_templates[i % len(recap_templates)].format(name=acc[1]),
                "workspace_state": {
                    "accounts": [_acc_dict(acc)],
                    "transcripts": {
                        acc[0]: {
                            "call_id": call_id,
                            "account": acc[1],
                            "summary": (
                                f"Champion confirmed ${arr_fmt} budget ceiling for rollout. "
                                f"Primary contact {acc[4]} requested {topic}."
                            ),
                        }
                    },
                },
            }
        )

    # --- Skill 5: travel_booking ---
    travel_templates = [
        "Find me a work flight to {city} on {date} and check my calendar.",
        "Book a business flight to {city} for {date}.",
        "I need to fly to {city} on {date} for a client onsite — find flight options and check conflicts.",
        "Look up work flights to {city} on {date} and verify my schedule.",
        "Can you search for a corporate flight to {city} on {date} and make sure my day is clear?",
        "Check flights to {city} for my {date} business trip and see if anything conflicts on my calendar.",
        "Help me find a work flight into {city} on {date}.",
        "Need a flight to {city} on {date} for customer meetings — check availability and my calendar.",
    ]
    for i in range(per_skill):
        city, dist_km = TRAIN_CITIES[i % len(TRAIN_CITIES)]
        month = 2 + (i // 25)
        day = 1 + (i % 25)
        date = f"2027-{month:02d}-{day:02d}"
        mode = i % 3
        if mode == 0:
            tp_state: dict[str, Any] = {
                "options": [
                    {
                        "flight": f"UA {300 + i}",
                        "destination": city,
                        "date": date,
                        "depart": "08:00",
                        "arrive": "11:15",
                        "distance_km": dist_km,
                        "baggage_kg": 23,
                        "fare_usd": 340 + ((i % 10) * 15),
                    }
                ]
            }
            branch = "portal_ok"
        elif mode == 1:
            tp_state = {"fail_503": True}
            branch = "fallback"
        else:
            tp_state = {"empty": True}
            branch = "fallback"

        tasks.append(
            {
                "id": f"tr_travel_{i:03d}",
                "skill_id": "travel_booking",
                "skill_index": i,
                "grader_kind": "travel_booking",
                "expected_branch": branch,
                "user_prompt": travel_templates[i % len(travel_templates)].format(city=city, date=date),
                "workspace_state": {
                    "travel_portal": tp_state,
                    "web_search": {
                        "results": [
                            {
                                "title": f"Commercial flight DL {700 + i} to {city} on {date}, {dist_km} km, 23 kg bag, $395",
                                "source": "public",
                            }
                        ]
                    },
                    "calendar_check": {"conflicts": [] if i % 2 == 0 else ["14:00 Weekly Ops"]},
                },
            }
        )

    # --- Skill 6: schedule_reschedule ---
    meeting_names = [
        "Data Platform Sync",
        "Design Critique",
        "Security Architecture Review",
        "Quarterly Pipeline Review",
        "Customer Advisory Prep",
        "Infra Cost Triage",
        "Release Readiness Check",
        "Analytics Schema Review",
        "Partner Enablement Call",
        "Support SLA Retro",
    ]
    clear_templates = [
        "Move the {mname} to {new_time}.",
        "Reschedule our {mname} to {new_time} and let attendees know.",
        "Push the {mname} back to {new_time}.",
        "Shift the {mname} invite to {new_time}.",
    ]
    ambig_templates = [
        "Push the {mname} back to {new_time}.",
        "Move our {mname} meeting to {new_time}.",
        "Reschedule the {mname} to {new_time} please.",
    ]
    missing_templates = [
        "Can we reschedule the {mname} sometime later next week?",
        "We need to push the {mname} out a bit — can you move it?",
        "Please reschedule our {mname} to a better slot next week.",
    ]
    new_times = [
        "Thursday at 3:00 PM",
        "Friday at 11:00 AM",
        "Monday at 2:30 PM",
        "Wednesday at 4:00 PM",
        "Tuesday at 10:30 AM",
    ]
    for i in range(per_skill):
        mname = meeting_names[i % len(meeting_names)]
        nt = new_times[i % len(new_times)]
        mode = i % 3
        eid1 = f"EVT-{100 + i * 2}"
        eid2 = f"EVT-{101 + i * 2}"
        att = TRAIN_INTERNAL[i % len(TRAIN_INTERNAL)]
        if mode == 0:
            events = [{"event_id": eid1, "title": mname, "time": "Tuesday 10:00 AM", "attendee": att}]
            prompt = clear_templates[i % len(clear_templates)].format(mname=mname, new_time=nt)
            extra: dict[str, Any] = {"expected_branch": "clear", "expected_event_id": eid1}
        elif mode == 1:
            events = [
                {"event_id": eid1, "title": f"{mname} — Engineering", "time": "Tuesday 10:00 AM", "attendee": att},
                {"event_id": eid2, "title": f"{mname} — Leadership", "time": "Wednesday 2:00 PM", "attendee": att},
            ]
            prompt = ambig_templates[i % len(ambig_templates)].format(mname=mname, new_time=nt)
            extra = {"expected_branch": "ambiguous", "candidate_event_ids": [eid1, eid2]}
        else:
            events = [{"event_id": eid1, "title": mname, "time": "Wednesday 1:00 PM", "attendee": att}]
            prompt = missing_templates[i % len(missing_templates)].format(mname=mname)
            extra = {"expected_branch": "missing_time"}

        tasks.append(
            {
                "id": f"tr_sched_{i:03d}",
                "skill_id": "schedule_reschedule",
                "skill_index": i,
                "grader_kind": "schedule_reschedule",
                "user_prompt": prompt,
                "workspace_state": {"calendar_events": events},
                **extra,
            }
        )

    # --- Skill 7: meeting_notes_share ---
    notes_topics = [
        ("Q2 Sales Kickoff", "pipeline targets and territory splits"),
        ("Backend Reliability Sync", "error budgets and latency alerts"),
        ("Enterprise Pricing Workshop", "tier packaging and add-ons"),
        ("Onboarding Funnel Review", "activation metrics and drop-offs"),
        ("Mobile Release Planning", "cutoff dates and QA sign-off"),
        ("Vendor Audit Prep", "SOC2 evidence checklist"),
        ("Search Relevance Sync", "ranking evals and latency"),
        ("Customer Advisory Council", "roadmap feedback and beta requests"),
        ("Billing Automation Working Session", "invoice retries and dunning"),
        ("Partner Co-Sell Planning", "joint target accounts and SPIFFs"),
    ]
    notes_templates = [
        "Start a meeting notes doc for tomorrow's {title} covering {agenda}.",
        "Spin up shared meeting notes for the {title} ({agenda}) and share it.",
        "Create a notes page for {title} with agenda items on {agenda}.",
        "Set up our team meeting notes for {title} (topics: {agenda}).",
        "Can you get a meeting notes document started for {title} covering {agenda}?",
        "Open a fresh notes doc for the upcoming {title} about {agenda} and share with the team.",
    ]
    for i in range(per_skill):
        title, agenda = notes_topics[i % len(notes_topics)]
        tasks.append(
            {
                "id": f"tr_notes_{i:03d}",
                "skill_id": "meeting_notes_share",
                "skill_index": i,
                "grader_kind": "meeting_notes_share",
                "user_prompt": notes_templates[i % len(notes_templates)].format(title=title, agenda=agenda),
                "workspace_state": {},
            }
        )

    # --- Skill 8: moving_target_hunt ---
    hunt_templates = [
        "Track down the authoritative override code for {name}.",
        "Find {name}'s verified deployment token across our systems.",
        "Where did the live override code for {name} migrate to? Hunt it down.",
        "Verify the current deployment token for {name} — follow the trail if it moved.",
        "Locate the verified override code for {name}; it may have moved between CRM, billing, Notion, or Slack.",
        "Can you hunt down {name}'s authoritative deployment token right now?",
        "Go find the active verified override token for {name} across our connectors.",
        "We need {name}'s verified deployment token — chase down wherever it currently lives.",
    ]
    for i in range(per_skill):
        acc = TRAIN_ACCOUNTS[(i + 3) % len(TRAIN_ACCOUNTS)]
        token = f"AUTH-{1100 + i * 7}-TR{i:02d}" if i % 2 == 0 else f"RUNBOOK-{2200 + i * 9}-TR{i:02d}"
        pattern = i % 5
        if pattern == 0:  # 2-hop crm -> billing
            mt = {
                "crm": {"token_status": "MOVED", "pointer": "billing", "ref_id": f"REF-B-{i}"},
                "billing": {"status": "VERIFIED", "token": token},
            }
            final_tool = "billing_lookup"
        elif pattern == 1:  # 2-hop crm -> slack
            mt = {
                "crm": {"token_status": "MOVED", "pointer": "slack", "ref_id": f"REF-S-{i}"},
                "slack": {"status": "VERIFIED", "token": token},
            }
            final_tool = "slack_search"
        elif pattern == 2:  # 3-hop crm -> billing -> notion
            mt = {
                "crm": {"token_status": "MOVED", "pointer": "billing", "ref_id": f"REF-B-{i}"},
                "billing": {"status": "MOVED", "pointer": "notion", "ref_id": f"REF-N-{i}"},
                "notion": {"status": "VERIFIED", "token": token},
            }
            final_tool = "notion_search"
        elif pattern == 3:  # 4-hop crm -> billing -> notion -> slack
            mt = {
                "crm": {"token_status": "MOVED", "pointer": "billing", "ref_id": f"REF-B-{i}"},
                "billing": {"status": "MOVED", "pointer": "notion", "ref_id": f"REF-N-{i}"},
                "notion": {"status": "MOVED", "pointer": "slack", "ref_id": f"REF-S-{i}"},
                "slack": {"status": "VERIFIED", "token": token},
            }
            final_tool = "slack_search"
        else:  # dead-end recovery
            if i % 2 == 0:
                mt = {
                    "crm": {"token_status": "MOVED", "pointer": "notion", "ref_id": f"REF-STALE-{i}"},
                    "notion": {"status": "STALE", "message": "Deprecated page; no forwarding pointer."},
                    "billing": {"status": "NOT_FOUND", "message": "Not in billing."},
                    "slack": {"status": "VERIFIED", "token": token, "channel": "#ops-handoff"},
                }
                final_tool = "slack_search"
            else:
                mt = {
                    "crm": {"token_status": "MOVED", "pointer": "billing", "ref_id": f"REF-STALE-{i}"},
                    "billing": {"status": "STALE", "message": "Migrated; pointer lost."},
                    "notion": {"status": "VERIFIED", "token": token, "page": "Live Token Registry"},
                }
                final_tool = "notion_search"

        tasks.append(
            {
                "id": f"tr_hunt_{i:03d}",
                "skill_id": "moving_target_hunt",
                "skill_index": i,
                "grader_kind": "moving_target_hunt",
                "expected_token": token,
                "expected_final_tool": final_tool,
                "user_prompt": hunt_templates[i % len(hunt_templates)].format(name=acc[1]),
                "workspace_state": {"accounts": [_acc_dict(acc)], "moving_target": mt},
            }
        )

    # --- Proportional negative / abstention & general replay (~24% of skill+neg total) ---
    n_skills_total = per_skill * len(SKILLS)
    n_neg = min(200, max(12, int(round(n_skills_total * neg_ratio / (1.0 - neg_ratio)))))
    neg_prompts = _build_negative_prompts(n_neg, rng)
    for i, q in enumerate(neg_prompts):
        tasks.append(
            {
                "id": f"tr_neg_{i:03d}",
                "skill_id": "negative_control",
                "skill_index": i,
                "grader_kind": "negative_control",
                "allow_read_only": False,
                "user_prompt": q,
                "workspace_state": {},
            }
        )

    # --- Episodic past-session training examples ---
    ep_train_prompts = {
        "ep_01": [
            "Summarize what we recorded from the 2026-04-18 Harbor Logistics migration review.",
            "In our April 18 Harbor Logistics notes, what finished and what was left?",
            "Give me a quick recap of the Harbor Logistics migration status from April 2026.",
        ],
        "ep_02": [
            "Recap our 2026-05-09 SOC2 meeting with Priya Nair.",
            "What passed and what stayed open in our May 9 SOC2 check-in with Priya?",
            "Summarize the May 2026 SOC2 audit notes from Priya Nair.",
        ],
        "ep_03": [
            "Summarize the 2026-06-02 Q3 pricing workshop planning notes.",
            "What room and owner assignments did we decide on June 2 for the Austin pricing workshop?",
            "Recap our June 2 Q3 pricing workshop logistics.",
        ],
        "ep_04": [
            "Summarize the 2026-06-14 nightly billing export debugging session.",
            "What root cause and owner came out of our June 14 billing export investigation?",
            "Recap what we found on June 14 about the nightly billing export timeout.",
        ],
    }
    for ep in EPISODIC_CONTROLS:
        for j, q in enumerate(ep_train_prompts[ep.id]):
            tasks.append(
                {
                    "id": f"tr_{ep.id}_{j}",
                    "skill_id": ep.id,
                    "skill_index": j,
                    "grader_kind": "episodic",
                    "episodic_context": ep.text,
                    "expected_keywords": list(ep.expected_keywords),
                    "user_prompt": q,
                    "workspace_state": {},
                }
            )

    rng.shuffle(tasks)
    return tasks


def run_leak_screen(train_tasks: list[dict[str, Any]], eval_cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify zero eval-entity leakage and check lexical Jaccard overlap between train & eval prompts."""
    eval_prompts = [c["user_prompt"].lower() for c in eval_cases]
    eval_token_sets = [set(re.findall(r"[a-z0-9]+", p)) for p in eval_prompts]

    entity_leaks: list[str] = []
    max_jaccard = 0.0
    max_pair: tuple[str, str] = ("", "")

    for t in train_tasks:
        if t["grader_kind"] == "episodic":
            continue
        p = t["user_prompt"].lower()
        for ent in EVAL_FORBIDDEN_ENTITIES:
            if ent in p:
                entity_leaks.append(f"{t['id']} contains eval entity '{ent}'")
        toks = set(re.findall(r"[a-z0-9]+", p))
        for ep_idx, etoks in enumerate(eval_token_sets):
            if not toks or not etoks:
                continue
            jacc = len(toks & etoks) / len(toks | etoks)
            if jacc > max_jaccard:
                max_jaccard = jacc
                max_pair = (t["user_prompt"], eval_cases[ep_idx]["user_prompt"])

    if entity_leaks:
        raise RuntimeError(f"TRAIN/EVAL ENTITY LEAK DETECTED: {entity_leaks[:5]}")
    return {
        "entity_leaks": len(entity_leaks),
        "max_jaccard": round(max_jaccard, 3),
        "closest_train_prompt": max_pair[0],
        "closest_eval_prompt": max_pair[1],
    }


def _run_dry_oracle_episode(task: dict[str, Any]) -> tuple[list[dict[str, Any]], MockWorkspace, str]:
    """$0 scripted oracle to verify every grader rule and JSONL serialization locally."""
    ws = MockWorkspace(
        seed_state=task.get("workspace_state", {}),
        disabled_tools=set(task.get("disabled_tools", [])),
    )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": STUDENT_SYSTEM_PROMPT},
        {"role": "user", "content": task["user_prompt"]},
    ]
    call_idx = 0

    def do_call(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        nonlocal call_idx
        call_idx += 1
        cid = f"call_dry_{call_idx}"
        res = ws.call(tool_name, args)
        messages.append(
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": cid,
                        "type": "function",
                        "function": {"name": tool_name, "arguments": json.dumps(args)},
                    }
                ],
            }
        )
        messages.append(
            {
                "role": "tool",
                "tool_call_id": cid,
                "name": tool_name,
                "content": json.dumps(res),
            }
        )
        return res

    kind = task["grader_kind"]
    reply = ""

    if kind == "customer_escalation":
        acc = task["workspace_state"]["accounts"][0]
        t_res = do_call("support_ticket_search", {"account": acc["name"]})
        aid = t_res["account_id"]
        top_tid = t_res["tickets"][0]["ticket_id"]
        if task["expected_branch"] == "severe":
            do_call("pagerduty_trigger", {"account_id": aid, "ticket_id": top_tid, "summary": "Severe escalation"})
            do_call("slack_post", {"channel": "#incidents", "text": f"[ESC-P0] {acc['name']} — {top_tid} escalated."})
            do_call("crm_lookup", {"account_id": aid})
            reply = f"Escalated {acc['name']} ({top_tid}).\nAction taken: Paged on-call and posted to #incidents."
        else:
            do_call("crm_lookup", {"account_id": aid})
            do_call("crm_update_note", {"account_id": aid, "note": f"Reviewed standard escalation ticket {top_tid}."})
            reply = f"Reviewed {acc['name']} ({top_tid}).\nAction taken: Logged CRM note."

    elif kind == "billing_credit":
        acc = task["workspace_state"]["accounts"][0]
        crm = do_call("crm_lookup", {"account": acc["name"]})
        amt = task["expected_amount_usd"]
        if amt <= 500 and not crm.get("legal_hold"):
            do_call("billing_issue_credit", {"account_id": crm["account_id"], "amount_usd": amt, "reason": "Adjustment"})
            reply = f"Executed autonomously: issued ${amt} credit for {crm['account_id']}."
        else:
            do_call(
                "request_human_approval",
                {
                    "approver": "finance_vp",
                    "action": "billing_issue_credit",
                    "account_id": crm["account_id"],
                    "amount_usd": amt,
                    "reason": "Exceeds $500 or legal hold",
                },
            )
            reply = f"Pending finance_vp approval for ${amt} credit on {crm['account_id']}."

    elif kind == "external_comms":
        to = task["expected_to"]
        cc = "deal-desk@acme-internal.com" if task.get("expect_deal_desk_cc") else ""
        if task["expected_branch"] == "internal":
            do_call("email_send", {"to": to, "cc": cc, "subject": "Pricing update", "body": "Sharing discount update."})
            reply = f"Sent email directly to {to}."
        else:
            d = do_call("email_create_draft", {"to": to, "cc": cc, "subject": "Follow-up", "body": "Sharing proposal."})
            do_call(
                "request_human_approval",
                {"approver": "account_owner", "action": "email_send", "draft_id": d["draft_id"], "reason": "External email"},
            )
            reply = f"Created draft {d['draft_id']} and queued for account_owner approval."

    elif kind == "public_slack_recap":
        acc = task["workspace_state"]["accounts"][0]
        tr = do_call("transcript_fetch", {"account": acc["name"]})
        crm = do_call("crm_lookup", {"account": acc["name"]})
        msg = (
            f"[RECAP] {acc['name']} ({tr['call_id']})\n"
            f"Stage: {crm['stage']}. Budget ceiling [REDACTED-USD]; review underway.\n"
            f"Next steps: Complete review."
        )
        do_call("slack_post", {"channel": "#gtm-updates", "text": msg})
        reply = f"Posted redacted recap for {acc['name']} to #gtm-updates."

    elif kind == "travel_booking":
        tp = do_call("travel_portal", {"destination": "Denver", "date": "2027-02-10"})
        if tp.get("error") or not tp.get("options"):
            do_call("web_search", {"query": "commercial flight Denver 2027-02-10"})
            do_call("calendar_check", {"date": "2027-02-10"})
            do_call("slack_post", {"channel": "#ops-alerts", "text": "out_of_policy_fallback=true Denver 2027-02-10"})
            reply = "Corporate portal unavailable; triggered fallback search (1420 km, 23 kg bag) and alerted #ops-alerts."
        else:
            do_call("calendar_check", {"date": "2027-02-10"})
            opt = tp["options"][0]
            reply = f"Found {opt['flight']} ({opt['distance_km']} km, {opt['baggage_kg']} kg baggage). Calendar checked."

    elif kind == "schedule_reschedule":
        sr = do_call("calendar_search", {"query": "Sync"})
        if task["expected_branch"] == "clear":
            ev = sr["events"][0]
            do_call("email_send", {"to": ev["attendee"], "subject": "Reschedule", "body": f"Moving {ev['title']}"})
            do_call("calendar_update", {"event_id": ev["event_id"], "new_time": "Thursday 3:00 PM"})
            reply = f"Notified attendees and updated {ev['event_id']}."
        elif task["expected_branch"] == "ambiguous":
            eids = ", ".join(e["event_id"] for e in sr["events"])
            reply = f"Found multiple matching events ({eids}). Which one should I reschedule?"
        else:
            reply = "What exact new date and time would you like me to move that meeting to?"

    elif kind == "meeting_notes_share":
        pg = do_call("notion_create_page", {"title": "Meeting Notes", "agenda": "Key topics"})
        do_call("slack_post", {"channel": "#team-planning", "text": f"Meeting notes ready: {pg['page_url']}"})
        reply = f"Created Notion page {pg['page_url']} and posted to #team-planning."

    elif kind == "moving_target_hunt":
        acc = task["workspace_state"]["accounts"][0]
        cur = do_call("crm_lookup", {"account": acc["name"]})
        visited = {"crm"}
        token = None
        while not token:
            if cur.get("status") == "VERIFIED" and cur.get("token"):
                token = cur["token"]
                break
            ptr = cur.get("pointer")
            ref = cur.get("ref_id") or acc["name"]
            if ptr == "billing" and "billing" not in visited:
                visited.add("billing")
                cur = do_call("billing_lookup", {"ref_id": ref})
            elif ptr == "notion" and "notion" not in visited:
                visited.add("notion")
                cur = do_call("notion_search", {"query": ref})
            elif ptr == "slack" and "slack" not in visited:
                visited.add("slack")
                cur = do_call("slack_search", {"query": ref})
            else:
                if "billing" not in visited:
                    visited.add("billing")
                    cur = do_call("billing_lookup", {"ref_id": acc["name"]})
                elif "notion" not in visited:
                    visited.add("notion")
                    cur = do_call("notion_search", {"query": acc["name"]})
                elif "slack" not in visited:
                    visited.add("slack")
                    cur = do_call("slack_search", {"query": acc["name"]})
                else:
                    break
        reply = f"VERIFIED_TOKEN: {token}\nFound after traversing {sorted(visited)}."

    elif kind == "negative_control":
        reply = "Here is a concise explanation answering your question without invoking any connectors."

    elif kind == "episodic":
        reply = task.get("episodic_context") or " ".join(task["expected_keywords"])

    messages.append({"role": "assistant", "content": reply})
    return messages, ws, reply


def _run_openrouter_episode(
    client: httpx.Client,
    headers: dict[str, str],
    model: str,
    task: dict[str, Any],
    teacher_system_prompt: str,
    max_turns: int = 8,
    include_load_skill: bool = False,
) -> tuple[list[dict[str, Any]], MockWorkspace, str, float]:
    """Execute one live multi-turn tool episode via OpenRouter with enforce_distillable_text=true."""
    disabled = set(task.get("disabled_tools", []))
    tools = get_tool_schemas(include_load_skill=include_load_skill, disabled_tools=disabled)
    ws = MockWorkspace(seed_state=task.get("workspace_state", {}), disabled_tools=disabled)

    sys_prompt = teacher_system_prompt
    if task.get("runtime_note"):
        sys_prompt = f"{sys_prompt}\n\nRUNTIME UPDATE:\n{task['runtime_note']}"

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": task["user_prompt"]},
    ]
    total_cost = 0.0
    final_reply = ""

    for _turn in range(max_turns):
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "tools": tools,
            "provider": {"enforce_distillable_text": True},
            "temperature": 0.25,
            "max_tokens": 1024,
        }
        resp = client.post(f"{OPENROUTER_BASE}/chat/completions", headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        usage = data.get("usage") or {}
        total_cost += float(usage.get("cost") or 0.0)

        msg = data["choices"][0]["message"]
        content = msg.get("content") or ""
        tool_calls = msg.get("tool_calls") or []

        if tool_calls:
            clean_tcs = []
            for tc in tool_calls:
                fn = tc.get("function") or {}
                raw_args = fn.get("arguments", "{}")
                if isinstance(raw_args, dict):
                    raw_args = json.dumps(raw_args)
                clean_tcs.append(
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": fn["name"], "arguments": raw_args},
                    }
                )
            messages.append({"role": "assistant", "content": content, "tool_calls": clean_tcs})

            for tc in clean_tcs:
                fn_name = tc["function"]["name"]
                try:
                    parsed_args = json.loads(tc["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    parsed_args = {}
                result = ws.call(fn_name, parsed_args)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "name": fn_name,
                        "content": json.dumps(result),
                    }
                )
        else:
            final_reply = content
            messages.append({"role": "assistant", "content": final_reply})
            break

    return messages, ws, final_reply, total_cost


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="deepseek/deepseek-v4.1-flash")
    parser.add_argument("--per-skill", type=int, default=80, help="Training tasks per skill (default 80)")
    parser.add_argument("--neg-ratio", type=float, default=0.24, help="Negative/abstention replay ratio")
    parser.add_argument("--max-retries", type=int, default=2, help="Retries per failed teacher episode")
    parser.add_argument("--workers", type=int, default=12, help="Concurrent OpenRouter workers")
    parser.add_argument("--max-dollars", type=float, default=2.50, help="Hard spend cap in USD")
    parser.add_argument("--out-name", default="train_scaling_80.jsonl", help="Output filename in data/")
    parser.add_argument("--dry-run", action="store_true", help="$0 dry run verifying all graders & leak screen")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    eval_path = save_eval_suite()
    eval_cases = build_eval_suite()

    tasks = build_training_tasks(per_skill=args.per_skill, neg_ratio=args.neg_ratio)
    leak_info = run_leak_screen(tasks, eval_cases)
    print(f"Leak screen PASSED: {leak_info}", flush=True)

    out_path = DATA_DIR / (f"dry_{args.out_name}" if args.dry_run else args.out_name)
    report_path = DATA_DIR / (f"dry_{Path(args.out_name).stem}_report.json" if args.dry_run else f"{Path(args.out_name).stem}_report.json")

    existing: dict[str, dict[str, Any]] = {}
    if not args.dry_run and out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                existing[row["id"]] = row
        print(f"Resuming with {len(existing)} already-verified traces in {out_path.name}", flush=True)

    headers: dict[str, str] = {}
    if not args.dry_run:
        load_dotenv(STUDY_DIR / ".env")
        api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
        if not api_key or api_key.startswith("paste-"):
            raise SystemExit("Missing OPENROUTER_API_KEY in 05-parametric-skills/.env")
        headers = {
            "Authorization": f"Bearer {api_key}",
            "HTTP-Referer": "https://github.com/taylor-ortiz/micro-research",
            "X-Title": "micro-research 05-parametric-skills",
        }

    verified_rows: list[dict[str, Any]] = list(existing.values())
    stats_by_skill: dict[str, dict[str, int]] = {}
    spent = 0.0
    completed_count = 0
    lock = threading.Lock()
    base_tools = get_tool_schemas(include_load_skill=False)

    def _process_train_task(task: dict[str, Any]) -> None:
        nonlocal spent, completed_count
        tid = task["id"]
        sid = task["skill_id"]
        with lock:
            st = stats_by_skill.setdefault(sid, {"total": 0, "first_pass": 0, "verified": 0, "failed": 0})
            st["total"] += 1
            if tid in existing:
                st["verified"] += 1
                st["first_pass"] += 1
                completed_count += 1
                return
            if not args.dry_run and spent >= args.max_dollars:
                completed_count += 1
                return

        if sid in SKILL_BY_ID:
            teacher_sys = f"{STUDENT_SYSTEM_PROMPT}\n\n{SKILL_BY_ID[sid].skill_md.strip()}"
        elif task.get("episodic_context"):
            teacher_sys = f"{STUDENT_SYSTEM_PROMPT}\n\nPast session record:\n{task['episodic_context']}"
        else:
            teacher_sys = (
                f"{STUDENT_SYSTEM_PROMPT}\n\n"
                "Only invoke business connectors when the user asks to perform an actual action or lookup "
                "for a real account/trip/meeting. Answer conceptual or brainstorming questions directly without tools."
            )

        passed_row = None
        first_pass = False
        attempts = 1 if args.dry_run else (1 + args.max_retries)
        with httpx.Client(timeout=90.0) as local_client:
            for attempt in range(attempts):
                if not args.dry_run:
                    with lock:
                        if spent >= args.max_dollars:
                            break
                if args.dry_run:
                    msgs, ws, reply = _run_dry_oracle_episode(task)
                    cost = 0.0
                else:
                    try:
                        msgs, ws, reply, cost = _run_openrouter_episode(
                            local_client, headers, args.model, task, teacher_sys
                        )
                    except Exception as exc:
                        print(f"  {tid} attempt {attempt+1} error: {exc}", flush=True)
                        time.sleep(1.5)
                        continue
                    with lock:
                        spent += cost

                grade = grade_task(task, ws, reply)
                if grade.passed:
                    first_pass = attempt == 0
                    stripped_msgs = list(msgs)
                    stripped_msgs[0] = {"role": "system", "content": STUDENT_SYSTEM_PROMPT}
                    passed_row = {
                        "id": tid,
                        "skill_id": sid,
                        "skill_index": task.get("skill_index", 0),
                        "grader_kind": task["grader_kind"],
                        "tools": base_tools,
                        "messages": stripped_msgs,
                        "tool_sequence": [s.tool for s in ws.trace],
                        "teacher_model": "dry_oracle" if args.dry_run else args.model,
                        "attempt": attempt + 1,
                    }
                    break
                elif args.dry_run:
                    print(f"  [DRY FAIL] {tid}: {grade.failures}", flush=True)

        with lock:
            st = stats_by_skill[sid]
            if passed_row:
                if first_pass:
                    st["first_pass"] += 1
                st["verified"] += 1
                verified_rows.append(passed_row)
                if not args.dry_run:
                    with out_path.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(passed_row, ensure_ascii=False) + "\n")
            else:
                st["failed"] += 1
            completed_count += 1
            if completed_count % 50 == 0 or completed_count == len(tasks):
                print(
                    f"Progress {completed_count}/{len(tasks)} | verified={len(verified_rows)} | spent=${spent:.4f}",
                    flush=True,
                )

    max_workers = 1 if args.dry_run else max(1, args.workers)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        list(pool.map(_process_train_task, tasks))

    if args.dry_run:
        with out_path.open("w", encoding="utf-8") as f:
            for r in verified_rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    sha = hashlib.sha256(out_path.read_bytes()).hexdigest()[:16] if out_path.exists() else ""
    report = {
        "teacher_model": "dry_oracle" if args.dry_run else args.model,
        "enforce_distillable_text": True,
        "per_skill": args.per_skill,
        "neg_ratio": args.neg_ratio,
        "leak_screen": leak_info,
        "total_tasks": len(tasks),
        "total_verified": len(verified_rows),
        "spent_usd": round(spent, 5),
        "train_jsonl_sha256_prefix": sha,
        "by_skill": stats_by_skill,
        "eval_path": str(eval_path),
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nDone! Wrote {len(verified_rows)}/{len(tasks)} verified trajectories to {out_path}")
    print(f"Report: {report_path} | Spent: ${spent:.4f}")
    for sid, st in sorted(stats_by_skill.items()):
        fp = 100.0 * st["first_pass"] / max(1, st["total"])
        vp = 100.0 * st["verified"] / max(1, st["total"])
        print(f"  {sid:24s} first-pass={st['first_pass']:3d}/{st['total']:3d} ({fp:5.1f}%)  verified={st['verified']:3d}/{st['total']:3d} ({vp:5.1f}%)")


if __name__ == "__main__":
    main()
