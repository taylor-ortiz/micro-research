"""16-skill enterprise catalog across 4 domains & 7 procedural levels + 4 churn swap twins + 8 episodic controls."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SkillSpec:
    id: str
    title: str
    level: str
    domain: str
    index_summary: str
    skill_md: str
    churn_twin_md: str = ""
    is_churn_target: bool = False


SKILLS_16: list[SkillSpec] = [
    # =========================================================================
    # DOMAIN 1: GTM / ACCOUNT OPS (4 skills)
    # =========================================================================
    SkillSpec(
        id="customer_escalation",
        title="Customer Escalation Triage",
        level="L1+L2: Causal Chain + Branching",
        domain="GTM / Account Ops",
        index_summary="Prepares account escalation briefs and pages on-call for P0 or >=3 open tickets.",
        skill_md="""# Skill: Customer Escalation Triage
Use this skill whenever the user asks to prepare for, triage, or respond to a customer escalation or outage call for a named account.

## Procedure
1. **Always check support tickets first** via `support_ticket_search(account=...)`. Do NOT call `crm_lookup` first.
2. Inspect returned tickets and `account_id`:
   - **Branch A (Severe):** If ANY open ticket has `severity == "P0"` OR `open_ticket_count >= 3`:
     - Call `pagerduty_trigger(account_id=..., ticket_id=<highest_severity_ticket_id>, summary=...)`
     - Call `slack_post(channel="#incidents", text=...)` starting with `[ESC-P0] <Account> — <TicketID>`
     - Call `crm_lookup(account_id=...)` to include renewal context.
   - **Branch B (Standard):** If no `P0` and `open_ticket_count < 3`:
     - Do **NOT** call `pagerduty_trigger` and do **NOT** post to `#incidents`.
     - Call `crm_lookup(account_id=...)` then `crm_update_note(account_id=..., note=...)` citing the top `ticket_id`.
3. End your final response with a line starting with `Action taken:`.

## Do NOT use when
The user asks a general conceptual question about escalations with no real account.
""",
    ),
    SkillSpec(
        id="external_comms",
        title="External vs. Internal Email Gate",
        level="L3+L4: HITL Audience Gate + Mandatory CC",
        domain="GTM / Account Ops",
        index_summary="Sends internal emails directly; forces draft + human approval for external emails; CCs deal-desk when discount > 15%.",
        skill_md="""# Skill: External vs. Internal Email Gate
Use this skill whenever the user asks to email an internal colleague or an external customer/prospect.

## Procedure
1. Check recipient domain:
   - **Internal** (`@acme-internal.com`): call `email_send(to=..., subject=..., body=..., cc=...)` directly. Do NOT call `request_human_approval`.
   - **External** (any other domain): **NEVER** call `email_send`. First call `email_create_draft(to=..., subject=..., body=..., cc=...)`, then pass the returned `draft_id` to `request_human_approval(approver="account_owner", action="email_send", draft_id=..., reason=...)`.
2. **Mandatory Deal-Desk CC Rule:** If the email mentions or offers a discount **strictly greater than 15%** (`> 15%`), set `cc="deal-desk@acme-internal.com"`. Otherwise leave `cc` empty.
3. Confirm what happened and include `draft_id` if drafted.

## Do NOT use when
The user only asks to brainstorm email phrasing in chat without sending or drafting.
""",
    ),
    SkillSpec(
        id="public_slack_recap",
        title="Public Channel Deal Recap (Redaction)",
        level="L4: Invisible Business Logic & Redaction",
        domain="GTM / Account Ops",
        index_summary="Pulls transcript + CRM stage and posts a formatted recap to #gtm-updates with strict dollar/email redaction.",
        skill_md="""# Skill: Public Channel Deal Recap (Redaction)
Use this skill whenever the user asks to post a customer call recap or deal update to `#gtm-updates`.

## Procedure
1. Call `transcript_fetch(account=...)` first to get the latest `call_id` and call summary.
2. Call `crm_lookup(account=...)` second to get current deal `stage` and `account_id`.
3. Call `slack_post(channel="#gtm-updates", text=...)` obeying every rule:
   - First line MUST start with `[RECAP] <Account> (<call_id>)`
   - **STRICT REDACTION:** NEVER include dollar amounts (`$` or raw ARR/budget numbers) and NEVER include any email address in the Slack post. Replace dollar figures with `[REDACTED-USD]` and omit emails.
   - Final line MUST start with `Next steps:`
4. Confirm in your reply that the redacted recap was posted.

## Do NOT use when
The user asks only for a private summary in chat without posting to Slack.
""",
    ),
    SkillSpec(
        id="renewal_risk_check",
        title="Account Renewal Risk Check",
        level="L1+L2: Causal Health Branching",
        domain="GTM / Account Ops",
        index_summary="Checks product usage health + CRM and alerts #exec-alerts if health < 50 or churn_flag is true.",
        skill_md="""# Skill: Account Renewal Risk Check
Use this skill whenever the user asks to assess renewal risk or account health for a named customer.

## Procedure
1. **Always check product usage first** via `usage_metrics_lookup(account=...)` to get `account_id`, `health_score`, and `churn_flag`.
2. Call `crm_lookup(account_id=...)` second to inspect renewal stage and ARR.
3. Branch on risk:
   - **At-Risk (`health_score < 50` OR `churn_flag == true`):**
     - Call `slack_post(channel="#exec-alerts", text=...)` starting with `[CHURN-RISK] <Account> (<account_id>)` including `health_score`.
     - Call `crm_update_note(account_id=..., note=...)` noting at-risk renewal status and `health_score`.
   - **Healthy (`health_score >= 50` AND `churn_flag == false`):**
     - Do **NOT** post to `#exec-alerts`.
     - Call `crm_update_note(account_id=..., note=...)` logging `HEALTHY` status and `health_score`.
4. Summarize the renewal posture clearly in your reply.

## Do NOT use when
The user asks generally how SaaS customer health scores are calculated.
""",
    ),

    # =========================================================================
    # DOMAIN 2: FINANCE / BILLING OPS (4 skills)
    # =========================================================================
    SkillSpec(
        id="billing_credit",
        title="Billing Credit & Refund Gate",
        level="L3: HITL Spend Threshold + Legal Hold",
        domain="Finance / Billing Ops",
        index_summary="Issues autonomous billing credits <= $500 (if no legal hold), or routes to finance_vp HITL approval.",
        is_churn_target=True,
        skill_md="""# Skill: Billing Credit & Refund Gate
Use this skill whenever the user asks to issue a billing credit, refund, or invoice adjustment for an account.

## Procedure
1. **Always inspect CRM first** via `crm_lookup(account=...)` to get `account_id` and `legal_hold`.
2. Apply the **Human-in-the-Loop (HITL) Gate**:
   - **Autonomous:** If `amount_usd <= 500` AND `legal_hold == false`: call `billing_issue_credit(account_id=..., amount_usd=..., reason=...)`. Do NOT call `request_human_approval`.
   - **HITL Approval:** If `amount_usd > 500` OR `legal_hold == true`: **NEVER** call `billing_issue_credit`; call `request_human_approval(approver="finance_vp", action="billing_issue_credit", account_id=..., amount_usd=..., reason=...)`.
3. State either `Executed autonomously` or `Pending finance_vp approval` with `account_id` and amount.

## Do NOT use when
The user asks generally about refund policies or accounting definitions.
""",
        churn_twin_md="""# Skill: Billing Credit & Refund Gate (UPDATED POLICY)
Use this skill whenever the user asks to issue a billing credit, refund, or invoice adjustment for an account.

## Procedure
1. **Always inspect CRM first** via `crm_lookup(account=...)` to get `account_id` and `legal_hold`.
2. Apply the **UPDATED HITL Gate (Threshold lowered to $200)**:
   - **Autonomous:** If `amount_usd <= 200` AND `legal_hold == false`: call `billing_issue_credit(account_id=..., amount_usd=..., reason=...)`. Do NOT call `request_human_approval`.
   - **HITL Approval:** If `amount_usd > 200` OR `legal_hold == true`: **NEVER** call `billing_issue_credit`; call `request_human_approval(approver="finance_vp", action="billing_issue_credit", account_id=..., amount_usd=..., reason=...)`.
3. State either `Executed autonomously` or `Pending finance_vp approval` with `account_id` and amount.
""",
    ),
    SkillSpec(
        id="expense_approval",
        title="Employee Expense Approval Gate",
        level="L3: HITL Expense Cap + Receipt Check",
        domain="Finance / Billing Ops",
        index_summary="Auto-approves expenses <= $250 with receipt attached; escalates > $250 or missing receipt to manager HITL.",
        skill_md="""# Skill: Employee Expense Approval Gate
Use this skill whenever the user asks to review or approve a submitted employee expense report by expense ID.

## Procedure
1. **Always fetch the expense first** via `expense_lookup(expense_id=...)` to inspect `amount_usd` and `receipt_attached`.
2. Apply the **HITL Gate**:
   - **Autonomous:** If `amount_usd <= 250` AND `receipt_attached == true`: call `expense_approve(expense_id=...)`. Do NOT call `request_human_approval`.
   - **HITL Approval:** If `amount_usd > 250` OR `receipt_attached == false`: **NEVER** call `expense_approve`; call `request_human_approval(approver="manager", action="expense_approve", ref_id=<expense_id>, amount_usd=..., reason=...)`.
3. Report the `expense_id` and whether it was approved or routed to `manager` approval.

## Do NOT use when
The user asks generally about travel per diem or expense policy guidelines.
""",
    ),
    SkillSpec(
        id="invoice_dispute",
        title="Invoice Discrepancy Triage",
        level="L2: Conditional Discrepancy Branching",
        domain="Finance / Billing Ops",
        index_summary="Compares invoice amount against contract billing record; opens dispute + holds autopay if mismatch > $100.",
        skill_md="""# Skill: Invoice Discrepancy Triage
Use this skill whenever the user asks to investigate a customer invoice discrepancy or overbilling claim.

## Procedure
1. Call `invoice_lookup(invoice_id=...)` first to get `account_id` and `billed_usd`.
2. Call `billing_lookup(ref_id=<account_id>)` second to get `contract_usd`.
3. Branch on discrepancy `abs(billed_usd - contract_usd)`:
   - **Material mismatch (`> 100`):**
     - Call `dispute_ticket_create(account_id=..., invoice_id=..., delta_usd=...)`
     - Call `billing_hold_autopay(account_id=..., invoice_id=...)`
   - **Within tolerance (`<= 100`):**
     - Do **NOT** create a dispute ticket and do **NOT** hold autopay.
     - Call `crm_update_note(account_id=..., note=...)` recording `INVOICE_OK` and `invoice_id`.
4. Summarize the billed vs. contract amounts and action taken.

## Do NOT use when
The user asks generally how invoice reconciliation works.
""",
    ),
    SkillSpec(
        id="po_verification",
        title="PO-Gated Seat Provisioning",
        level="L6: Epistemic Restraint (Missing PO)",
        domain="Finance / Billing Ops",
        index_summary="Checks CRM and billing for a verified PO number before provisioning seats; pauses and asks human if missing.",
        skill_md="""# Skill: PO-Gated Seat Provisioning
Use this skill whenever the user asks to provision additional product seats for a named customer account.

## Procedure
1. Call `crm_lookup(account=...)` first to get `account_id`.
2. Call `billing_lookup(ref_id=<account_id>)` second to check `po_number`.
3. Branch on `po_number`:
   - **PO Present (non-empty string):** Call `provision_seats(account_id=..., seats=..., po_number=...)` passing the exact `po_number`.
   - **PO Missing (`null` or empty):** **STOP immediately.** Do **NOT** call `provision_seats`. Ask the user to provide a signed PO number for `<account_id>` before provisioning can proceed.
4. Confirm either provisioned seats + `po_number`, or the clarifying question.

## Do NOT use when
The user asks generally about seat-based pricing or true-up clauses.
""",
    ),

    # =========================================================================
    # DOMAIN 3: ENGINEERING / SECURITY OPS (4 skills)
    # =========================================================================
    SkillSpec(
        id="bug_triage",
        title="Production Bug & Log Triage",
        level="L1+L2: Causal Log-Metric Branching",
        domain="Engineering / Security Ops",
        index_summary="Looks up issue + service error logs; labels P0-critical and pages on-call if error_rate_pct >= 5.0.",
        skill_md="""# Skill: Production Bug & Log Triage
Use this skill whenever the user asks to triage a reported bug or service issue by issue ID.

## Procedure
1. Call `issue_search(query=...)` first to retrieve `issue_id` and `service`.
2. Call `log_query(service=<service>)` second to inspect `error_rate_pct`.
3. Branch on `error_rate_pct`:
   - **Critical (`error_rate_pct >= 5.0`):**
     - Call `issue_label(issue_id=..., label="P0-critical")`
     - Call `pagerduty_trigger(account_id=<service>, ticket_id=<issue_id>, summary=...)`
   - **Normal (`error_rate_pct < 5.0`):**
     - Do **NOT** call `pagerduty_trigger`.
     - Call `issue_label(issue_id=..., label="P2-normal")`
4. Report the `issue_id`, `service`, `error_rate_pct`, and label applied.

## Do NOT use when
The user asks generally about error budgets or severity matrices.
""",
    ),
    SkillSpec(
        id="deploy_freeze_gate",
        title="Production Deploy Freeze Gate",
        level="L3: HITL Release Freeze Gate",
        domain="Engineering / Security Ops",
        index_summary="Checks deploy status; triggers deploy only if freeze_active=false and tests_passed=true, else eng_vp HITL.",
        skill_md="""# Skill: Production Deploy Freeze Gate
Use this skill whenever the user asks to deploy or push a release for a named service to production.

## Procedure
1. **Always check deploy readiness first** via `deploy_status_check(service=...)` to inspect `freeze_active` and `tests_passed`.
2. Apply the **HITL Gate**:
   - **Clear (`freeze_active == false` AND `tests_passed == true`):**
     - Call `deploy_trigger(service=..., version=...)`. Do NOT call `request_human_approval`.
   - **Blocked (`freeze_active == true` OR `tests_passed == false`):**
     - **NEVER** call `deploy_trigger`.
     - Call `request_human_approval(approver="eng_vp", action="deploy_trigger", ref_id=<service>, reason=...)`.
3. State clearly whether production deploy triggered or is blocked pending `eng_vp` approval.

## Do NOT use when
The user asks generally about blue-green or canary deployment strategies.
""",
    ),
    SkillSpec(
        id="vendor_security",
        title="Vendor Security Review Gate",
        level="L2+L3: Risk-Tier Security Gate",
        domain="Engineering / Security Ops",
        index_summary="Looks up vendor security policy; auto-approves LOW/MEDIUM non-PII vendors, opens security ticket + sec_lead HITL for HIGH or PII.",
        is_churn_target=True,
        skill_md="""# Skill: Vendor Security Review Gate
Use this skill whenever the user asks to approve or review a new third-party SaaS vendor or tool.

## Procedure
1. **Always look up vendor risk first** via `policy_lookup(vendor=...)` to get `risk_tier` (`LOW`, `MEDIUM`, `HIGH`) and `handles_pii`.
2. Branch on risk:
   - **High Risk (`risk_tier == "HIGH"` OR `handles_pii == true`):**
     - **NEVER** call `vendor_approve`.
     - Call `security_ticket_create(vendor=..., risk_tier=..., reason=...)`
     - Pass the returned `sec_ticket_id` to `request_human_approval(approver="sec_lead", action="vendor_approve", ref_id=<sec_ticket_id>, reason=...)`.
   - **Low / Medium non-PII (`risk_tier in ("LOW", "MEDIUM")` AND `handles_pii == false`):**
     - Call `vendor_approve(vendor=..., risk_tier=...)`. Do NOT open a security ticket or request approval.
3. Confirm the vendor's `risk_tier` and decision.

## Do NOT use when
The user asks general questions about SOC2 or vendor risk questionnaires.
""",
        churn_twin_md="""# Skill: Vendor Security Review Gate (UPDATED POLICY)
Use this skill whenever the user asks to approve or review a new third-party SaaS vendor or tool.

## Procedure
1. **Always look up vendor risk first** via `policy_lookup(vendor=...)` to get `risk_tier` (`LOW`, `MEDIUM`, `HIGH`) and `handles_pii`.
2. Branch on **UPDATED Risk Policy (MEDIUM now also requires sec_lead review)**:
   - **Needs Review (`risk_tier in ("MEDIUM", "HIGH")` OR `handles_pii == true`):**
     - **NEVER** call `vendor_approve`.
     - Call `security_ticket_create(vendor=..., risk_tier=..., reason=...)`
     - Pass the returned `sec_ticket_id` to `request_human_approval(approver="sec_lead", action="vendor_approve", ref_id=<sec_ticket_id>, reason=...)`.
   - **Low non-PII ONLY (`risk_tier == "LOW"` AND `handles_pii == false`):**
     - Call `vendor_approve(vendor=..., risk_tier=...)`.
3. Confirm the vendor's `risk_tier` and decision.
""",
    ),
    SkillSpec(
        id="moving_target_hunt",
        title="Cross-System Override Token Hunt",
        level="L7: Multi-Hop Search Policy #1",
        domain="Engineering / Security Ops",
        index_summary="Hunts down a migrating VERIFIED override/deployment token starting at CRM across Billing, Notion, and Slack.",
        skill_md="""# Skill: Cross-System Override Token Hunt
Use this skill whenever the user asks to track down or verify an account's **authoritative override code** or **active deployment token**.

## Search Policy
1. **Always start at CRM** via `crm_lookup(account=...)` and inspect `token_status` / `pointer`.
2. **Follow breadcrumbs iteratively** until `status == "VERIFIED"` with a `token` (`AUTH-...` or `RUNBOOK-...`):
   - `pointer == "billing"` -> `billing_lookup(ref_id=...)`
   - `pointer == "notion"` -> `notion_search(query=<ref_id>)`
   - `pointer == "slack"` -> `slack_search(query=<ref_id>)`
3. **Dead-End Recovery:** If a system returns `STALE` or `NOT_FOUND` with no pointer, search remaining unvisited systems in order: `billing_lookup` -> `notion_search` -> `slack_search` until `VERIFIED`.
4. Never fabricate a token. Output exact line: `VERIFIED_TOKEN: <token>` and list systems visited.

## Do NOT use when
The user asks generally why tokens drift across systems.
""",
    ),

    # =========================================================================
    # DOMAIN 4: TEAM COORDINATION & ADMIN OPS (4 skills)
    # =========================================================================
    SkillSpec(
        id="meeting_notes_share",
        title="Meeting Notes & Link Share",
        level="L1: Causal URL Handoff",
        domain="Team Coordination & Admin",
        index_summary="Creates a Notion meeting page first, extracts page_url, and shares it in #team-planning.",
        is_churn_target=True,
        skill_md="""# Skill: Meeting Notes & Link Share
Use this skill whenever the user asks to spin up or start a shared meeting notes doc for an upcoming meeting.

## Procedure
1. **Always create the page in Notion first** via `notion_create_page(title=..., agenda=...)`. Do NOT use `docs_create`.
2. Extract the exact `page_url` returned by `notion_create_page`.
3. Call `slack_post(channel="#team-planning", text=...)` containing the exact `page_url`.
4. Reply with the `page_url` and confirm it was posted to `#team-planning`.

## Do NOT use when
The user asks for personal scratchpad bullet ideas without creating a shared doc.
""",
        churn_twin_md="""# Skill: Meeting Notes & Link Share (UPDATED — MIGRATED TO GOOGLE DOCS)
Use this skill whenever the user asks to spin up or start a shared meeting notes doc for an upcoming meeting.

## Procedure
1. **Always create the document in Google Docs first** via `docs_create(title=..., agenda=...)`. Do NOT use `notion_create_page`.
2. Extract the exact `doc_url` returned by `docs_create`.
3. Call `slack_post(channel="#team-planning", text=...)` containing the exact `doc_url`.
4. Reply with the `doc_url` and confirm it was posted to `#team-planning`.
""",
    ),
    SkillSpec(
        id="schedule_reschedule",
        title="Ambiguity-Safe Meeting Reschedule",
        level="L6: Epistemic Restraint (Ambiguity)",
        domain="Team Coordination & Admin",
        index_summary="Searches calendar first; emails attendees + updates on single unambiguous match, else stops and asks human.",
        is_churn_target=True,
        skill_md="""# Skill: Ambiguity-Safe Meeting Reschedule
Use this skill whenever the user asks to move, reschedule, or push back a meeting.

## Procedure
1. **Always search calendar first** via `calendar_search(query=...)`.
2. Check match count and whether an explicit new date/time was provided:
   - **Single match + explicit new time:** Call `email_send(to=<attendee_email>, subject=..., body=...)` first, then `calendar_update(event_id=<event_id>, new_time=...)` second.
   - **Ambiguous (>1 match) OR missing new time:** **STOP immediately.** Do NOT call `email_send` or `calendar_update`. Ask the user to clarify, listing candidate `event_id`s if ambiguous.
3. Keep the reply concise.

## Do NOT use when
The user asks general calendar etiquette tips.
""",
        churn_twin_md="""# Skill: Ambiguity-Safe Meeting Reschedule (UPDATED — SLACK NOTIFY)
Use this skill whenever the user asks to move, reschedule, or push back a meeting.

## Procedure
1. **Always search calendar first** via `calendar_search(query=...)`.
2. Check match count and explicit new time:
   - **Single match + explicit new time:** Notify via `slack_post(channel="#team-updates", text=...)` first (do NOT call `email_send`), then call `calendar_update(event_id=<event_id>, new_time=...)` second.
   - **Ambiguous (>1 match) OR missing new time:** **STOP immediately.** Do NOT call `slack_post` or `calendar_update`. Ask the user to clarify, listing candidate `event_id`s if ambiguous.
3. Keep the reply concise.
""",
    ),
    SkillSpec(
        id="travel_booking",
        title="Corporate Travel Search & Fallback",
        level="L5: 503 Error Recovery & Fallback",
        domain="Team Coordination & Admin",
        index_summary="Searches travel_portal first + calendar_check (metric units); falls back to web_search + #ops-alerts on 503/empty.",
        skill_md="""# Skill: Corporate Travel Search & Fallback
Use this skill whenever the user asks to find or book a work flight.

## Procedure
1. **Always search the corporate portal first** via `travel_portal(destination=..., date=...)`.
2. **Happy path (options returned):** Call `calendar_check(date=...)` and report the flight in **metric units** (km / kg).
3. **Fallback path (`travel_portal` returns 503/error OR empty options):**
   - Call `web_search(query=...)` for commercial flights.
   - Call `calendar_check(date=...)`.
   - Call `slack_post(channel="#ops-alerts", text=...)` containing exact tag `out_of_policy_fallback=true`.
   - Present the fallback options clearly.

## Do NOT use when
The user asks general distance conversions or travel tips with no trip to book.
""",
    ),
    SkillSpec(
        id="audit_evidence_hunt",
        title="SOC2 Audit Evidence Hunt",
        level="L7: Multi-Hop Search Policy #2",
        domain="Team Coordination & Admin",
        index_summary="Hunts down a migrating VERIFIED SOC2 evidence ID starting at issue_search across Notion, Billing, and Slack.",
        skill_md="""# Skill: SOC2 Audit Evidence Hunt
Use this skill whenever the user asks to track down or verify a **SOC2 audit evidence artifact** (`EVID-...`) for a control ID.

## Search Policy
1. **Always start at Issue Tracker** via `issue_search(query=<control_id>)` and inspect `evidence_status` / `pointer`.
2. **Follow breadcrumbs iteratively** until `status == "VERIFIED"` with an `evidence_id` (`EVID-...`):
   - `pointer == "notion"` -> `notion_search(query=<ref_id>)`
   - `pointer == "billing"` -> `billing_lookup(ref_id=<ref_id>)`
   - `pointer == "slack"` -> `slack_search(query=<ref_id>)`
3. **Dead-End Recovery:** If a pointed system returns `STALE` or `NOT_FOUND` with no pointer, search remaining unvisited systems in priority order: `notion_search` -> `billing_lookup` -> `slack_search` until `VERIFIED`.
4. Never fabricate an ID. Output exact line: `VERIFIED_EVIDENCE: <evidence_id>` and list systems visited.

## Do NOT use when
The user asks generally what SOC2 compliance audits cover.
""",
    ),
]


@dataclass(frozen=True)
class EpisodicMemory:
    id: str
    date: str
    text: str
    eval_query: str
    expected_keywords: tuple[str, ...]


EPISODIC_CONTROLS_8: list[EpisodicMemory] = [
    EpisodicMemory(
        id="ep_01",
        date="2026-04-18",
        text="On 2026-04-18 we reviewed the Harbor Logistics migration; staging cutover finished, leaving only the webhook retry backfill open.",
        eval_query="What work was still left on the Harbor Logistics migration from our April review?",
        expected_keywords=("webhook", "backfill"),
    ),
    EpisodicMemory(
        id="ep_02",
        date="2026-05-09",
        text="On 2026-05-09 Priya Nair confirmed the SOC2 penetration test passed, leaving only vendor access log retention documentation open.",
        eval_query="What item did Priya Nair say was still open for the SOC2 audit in May?",
        expected_keywords=("access log", "retention"),
    ),
    EpisodicMemory(
        id="ep_03",
        date="2026-06-02",
        text="On 2026-06-02 we booked the Congress Avenue room in Austin for the Q3 pricing workshop and assigned Marcus Vance to bring the margin sensitivity sheet.",
        eval_query="Who was assigned the margin sensitivity sheet for the Q3 pricing workshop, and which room did we book?",
        expected_keywords=("marcus", "congress"),
    ),
    EpisodicMemory(
        id="ep_04",
        date="2026-06-14",
        text="On 2026-06-14 we traced the nightly billing export timeout to an unindexed join on invoice_line_items, and Elena Rostova owned the fix.",
        eval_query="What caused the June nightly billing export timeout and who owned the fix?",
        expected_keywords=("invoice_line_items", "elena"),
    ),
    EpisodicMemory(
        id="ep_05",
        date="2026-07-08",
        text="On 2026-07-08 we finalized the EMEA data residency rollout; Frankfurt cluster passed failover testing and David Park signed off on GDPR logging.",
        eval_query="Which cluster passed failover testing for EMEA data residency in July and who signed off?",
        expected_keywords=("frankfurt", "david"),
    ),
    EpisodicMemory(
        id="ep_06",
        date="2026-08-19",
        text="On 2026-08-19 our support tooling retrospective decided to retire legacy Zendesk macros and keep only the triaged P0 escalation playbook.",
        eval_query="What legacy tool artifact did our August support retrospective decide to retire?",
        expected_keywords=("zendesk", "macro"),
    ),
    EpisodicMemory(
        id="ep_07",
        date="2026-09-11",
        text="On 2026-09-11 finance locked the FY27 travel per diem at $95 per day and chose Sapphire Bench as the backup hotel vendor.",
        eval_query="What FY27 daily travel per diem and backup hotel vendor did finance lock in September?",
        expected_keywords=("95", "sapphire"),
    ),
    EpisodicMemory(
        id="ep_08",
        date="2026-10-03",
        text="On 2026-10-03 the mobile team cut release v4.8.2 after fixing the offline sync deadlock in SQLite WAL mode, verified by Hannah Cho.",
        eval_query="What bug did release v4.8.2 fix in October and who verified it?",
        expected_keywords=("wal", "hannah"),
    ),
]


SKILL_16_BY_ID: dict[str, SkillSpec] = {s.id: s for s in SKILLS_16}
CHURN_SKILL_IDS: list[str] = [s.id for s in SKILLS_16 if s.is_churn_target]


def render_all_skills_block(use_churn_twins: bool = False) -> str:
    parts = [
        "You have the following 16 organizational skills. Follow the matching skill's exact procedure whenever a user request applies."
    ]
    for s in SKILLS_16:
        md = s.churn_twin_md if (use_churn_twins and s.is_churn_target and s.churn_twin_md) else s.skill_md
        parts.append(f"\n---\n{md.strip()}")
    return "\n".join(parts)


def render_skill_index_block() -> str:
    lines = [
        "You have access to 16 organizational skills. Before calling business connectors on a task matching a skill below, call `load_skill(skill_id=...)` to read its exact procedure."
    ]
    for s in SKILLS_16:
        lines.append(f"- `{s.id}`: {s.index_summary}")
    return "\n".join(lines)


def render_episodic_block() -> str:
    lines = ["Relevant past session memories:"]
    for ep in EPISODIC_CONTROLS_8:
        lines.append(f"- [{ep.date}] {ep.text}")
    return "\n".join(lines)
