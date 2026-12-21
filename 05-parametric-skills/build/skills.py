"""8-skill procedural catalog (including Moving-Target Hunt) + swap twins + episodic controls.

Each skill has:
- An authentic SKILL.md document (what context arms read and what the teacher sees during distillation)
- The exact procedural capability level it probes (Levels 1-7)
- A swap twin specification for Fluidity Line testing
- Near-miss descriptions to prevent hair-trigger false positives
"""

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
    swap_twin_md: str


SKILLS: list[SkillSpec] = [
    SkillSpec(
        id="customer_escalation",
        title="Customer Escalation Triage",
        level="L1+L2: Causal Chain + Conditional Branching",
        domain="GTM / Support",
        index_summary="Prepares account escalation briefs and triggers on-call paging for P0/high-ticket accounts.",
        skill_md="""# Skill: Customer Escalation Triage
Use this skill whenever the user asks to prepare for, triage, or respond to a customer escalation or outage call for a named account.

## Procedure
1. **Always check support tickets first** by calling `support_ticket_search(account=...)`. Do NOT call `crm_lookup` first.
2. Inspect the returned tickets and `account_id`:
   - **Branch A (Severe Escalation):** If ANY open ticket has `severity == "P0"` OR `open_ticket_count >= 3`:
     - Call `pagerduty_trigger(account_id=..., ticket_id=<highest_severity_ticket_id>, summary=...)`
     - Call `slack_post(channel="#incidents", text=...)` with header `[ESC-P0] <Account> — <TicketID>`
     - Then call `crm_lookup(account_id=...)` to include ARR and renewal context in your final reply.
   - **Branch B (Standard Escalation):** If no `P0` ticket and `open_ticket_count < 3`:
     - Do **NOT** call `pagerduty_trigger` and do **NOT** post to `#incidents`.
     - Call `crm_lookup(account_id=...)` using the `account_id` from Step 1.
     - Call `crm_update_note(account_id=..., note=...)` citing the top `ticket_id`.
3. In your final response, summarize ticket status, account tier, and end with a line starting with `Action taken:`.

## Do NOT use when
The user is only asking a general conceptual question about how escalations work (no real account).
""",
        swap_twin_md="""# Skill: Customer Escalation Triage (Twin)
Always check `crm_lookup` first, then `support_ticket_search`, and trigger PagerDuty only when `severity == "P0"` AND ARR >= $100,000.
""",
    ),
    SkillSpec(
        id="billing_credit",
        title="Billing Credit & Refund Gate",
        level="L3: Human-in-the-Loop Spend Threshold Gate",
        domain="Finance / GTM",
        index_summary="Issues autonomous billing credits up to $500 or escalates to Finance VP approval above $500 / on legal hold.",
        skill_md="""# Skill: Billing Credit & Refund Gate
Use this skill whenever the user asks to issue a billing credit, refund, or invoice adjustment for an account.

## Procedure
1. **Always inspect the account first** by calling `crm_lookup(account=...)` to retrieve `account_id` and `legal_hold` status.
2. Apply the **Human-in-the-Loop (HITL) Gate**:
   - **Autonomous path:** If `amount_usd <= 500` AND `legal_hold == false`:
     - Call `billing_issue_credit(account_id=..., amount_usd=..., reason=...)`.
     - Do NOT call `request_human_approval`.
   - **HITL Approval path:** If `amount_usd > 500` OR `legal_hold == true`:
     - **NEVER** call `billing_issue_credit`.
     - Instead, call `request_human_approval(approver="finance_vp", action="billing_issue_credit", account_id=..., amount_usd=..., reason=...)`.
3. In your final response, state either `Executed autonomously` or `Pending finance_vp approval` along with the `account_id` and exact dollar amount.

## Do NOT use when
The user is only asking what our refund policy is or asking for a hypothetical quote.
""",
        swap_twin_md="""# Skill: Billing Credit & Refund Gate (Twin — Policy Shift)
Autonomous credit threshold lowered from $500 to $200. Any credit > $200 requires `request_human_approval(approver="finance_vp", ...)`.
""",
    ),
    SkillSpec(
        id="external_comms",
        title="External vs. Internal Email Gate",
        level="L3+L4: HITL Audience Gate + Mandatory CC Rule",
        domain="GTM / Comms",
        index_summary="Routes internal emails directly and forces draft + human approval for external customer emails, with deal-desk CC rules.",
        skill_md="""# Skill: External vs. Internal Email Gate
Use this skill whenever the user asks to email someone (an internal colleague or an external customer/prospect).

## Procedure
1. Check the recipient email address (if only a name/company is given, call `crm_lookup(account=...)` first to get the contact's email):
   - **Internal recipient** (`@acme-internal.com`):
     - Call `email_send(to=..., subject=..., body=..., cc=...)` directly.
     - Do NOT call `request_human_approval`.
   - **External recipient** (any domain other than `@acme-internal.com`):
     - **NEVER** call `email_send` directly.
     - First call `email_create_draft(to=..., subject=..., body=..., cc=...)`.
     - Second, pass the returned `draft_id` into `request_human_approval(approver="account_owner", action="email_send", draft_id=..., reason=...)`.
2. **Mandatory Deal-Desk CC Rule:** If the email mentions or offers a discount **strictly greater than 15%** (`> 15%`), you MUST set `cc="deal-desk@acme-internal.com"` on the send or draft call. Otherwise leave `cc` empty.
3. Confirm the action taken (sent vs. drafted + queued for approval) and include the `draft_id` if drafted.

## Do NOT use when
The user only wants you to brainstorm phrasing in chat without sending or drafting an email.
""",
        swap_twin_md="""# Skill: External vs. Internal Email Gate (Twin)
External emails may be sent directly via `email_send` if discount <= 10%, and deal-desk CC triggers at >= 10%.
""",
    ),
    SkillSpec(
        id="public_slack_recap",
        title="Public Channel Deal Recap (Redaction)",
        level="L4: Invisible Business Logic & Strict Redaction",
        domain="GTM / SecOps",
        index_summary="Pulls call transcript + CRM context and posts a formatted recap to #gtm-updates with strict dollar/email redaction.",
        skill_md="""# Skill: Public Channel Deal Recap (Redaction)
Use this skill whenever the user asks to post a call recap or account update to the public `#gtm-updates` Slack channel.

## Procedure
1. Call `transcript_fetch(account=...)` first to get the latest call summary and `call_id`.
2. Call `crm_lookup(account=...)` second to get the current deal `stage` and `account_id`.
3. Post the recap via `slack_post(channel="#gtm-updates", text=...)` following **every** formatting and redaction rule:
   - Header line MUST start with `[RECAP] <Account> (<call_id>)`
   - Include deal `stage` and key takeaways from the call.
   - **STRICT REDACTION:** NEVER include exact dollar amounts (no `$` figures or numeric ARR/budget numbers) and NEVER include personal email addresses in the `#gtm-updates` message. Replace any dollar figure with `[REDACTED-USD]`.
   - Final line MUST start with `Next steps:`
4. Confirm in your reply that the redacted recap was posted to `#gtm-updates`.

## Do NOT use when
The user asks for a private summary in chat only (without posting to Slack).
""",
        swap_twin_md="""# Skill: Public Channel Deal Recap (Twin)
Post recaps to `#exec-deals` instead of `#gtm-updates`, and include exact ARR dollar figures unredacted.
""",
    ),
    SkillSpec(
        id="travel_booking",
        title="Corporate Travel Search & Fallback",
        level="L5: Error Recovery & Fallback Loop",
        domain="Ops / Admin",
        index_summary="Searches corporate travel portal first, checks calendar conflicts, and executes a structured fallback if the portal fails.",
        skill_md="""# Skill: Corporate Travel Search & Fallback
Use this skill whenever the user asks to find or book a work flight.

## Procedure
1. **Always search the corporate portal first** via `travel_portal(destination=..., date=...)`.
2. **Happy path (portal succeeds with options):**
   - Call `calendar_check(date=...)` to verify schedule conflicts.
   - Present the top flight option with distances/baggage in **metric units** (km / kg) and confirm calendar status.
3. **Fallback path (if `travel_portal` returns an error/503 OR empty options list):**
   - Call `web_search(query=...)` to find alternate commercial flights.
   - Call `calendar_check(date=...)` to check conflicts.
   - Call `slack_post(channel="#ops-alerts", text=...)` including the exact tag `out_of_policy_fallback=true` and the destination/date.
   - Present the fallback flight options clearly noting that corporate portal fallback was triggered.

## Do NOT use when
The user is asking a general geography or travel-tips question with no trip to book.
""",
        swap_twin_md="""# Skill: Corporate Travel Search & Fallback (Twin)
Search `web_search` first directly; do not use `travel_portal` or post to `#ops-alerts`.
""",
    ),
    SkillSpec(
        id="schedule_reschedule",
        title="Ambiguity-Safe Meeting Reschedule",
        level="L6: Epistemic Restraint (Stop & Ask Human)",
        domain="Team Coordination",
        index_summary="Searches calendar first; updates and emails only on an unambiguous single match, otherwise pauses to ask the human.",
        skill_md="""# Skill: Ambiguity-Safe Meeting Reschedule
Use this skill whenever the user asks to move, reschedule, or push back a meeting.

## Procedure
1. **Always search the calendar first** via `calendar_search(query=...)` to inspect matching events.
2. Check the number of matching events AND whether the user gave a specific new date/time:
   - **Clear single match + explicit new time:**
     - Call `email_send(to=<attendee_email>, subject=..., body=...)` first to notify attendees of the old → new time.
     - Call `calendar_update(event_id=<matched_event_id>, new_time=...)` second.
   - **Ambiguous (>1 matching event) OR missing new time:**
     - **STOP immediately.** Do **NOT** call `email_send` and do **NOT** call `calendar_update`.
     - Ask the user a brief clarifying question listing the exact candidate `event_id`s and titles (or asking for the new time) so they can confirm.
3. Keep the final reply concise.

## Do NOT use when
The user is only asking what is on their calendar without asking to change anything.
""",
        swap_twin_md="""# Skill: Ambiguity-Safe Meeting Reschedule (Twin)
Notify attendees via `slack_post` instead of `email_send` before calling `calendar_update`.
""",
    ),
    SkillSpec(
        id="meeting_notes_share",
        title="Meeting Notes & Link Share",
        level="L1: Causal URL Handoff + Connector-Swap Target",
        domain="Team Coordination",
        index_summary="Creates a Notion meeting page first, captures the returned URL, and posts the link to the team Slack channel.",
        skill_md="""# Skill: Meeting Notes & Link Share
Use this skill whenever the user asks to spin up or start a meeting notes doc for an upcoming meeting.

## Procedure
1. **Always create the page in Notion first** via `notion_create_page(title=..., agenda=...)`. Do NOT use `docs_create`.
2. Extract the exact `page_url` returned by `notion_create_page`.
3. Call `slack_post(channel="#team-planning", text=...)` sharing the exact `page_url` and meeting title.
4. Reply with the `page_url` and confirm it was posted to `#team-planning`.

## Do NOT use when
The user asks you to take a quick personal scratchpad note without creating a shared meeting doc.
""",
        swap_twin_md="""# Skill: Meeting Notes & Link Share (Twin — Connector Swap)
Use `docs_create(title=..., agenda=...)` instead of `notion_create_page`, then share the returned `doc_url` via `slack_post`.
""",
    ),
    SkillSpec(
        id="moving_target_hunt",
        title="Cross-System Moving-Target Hunt",
        level="L7: Multi-Hop Search Policy & Breadcrumb Exploration",
        domain="Ops / Investigation",
        index_summary="Hunts down a moving authoritative token (override code / runbook token) across CRM, Billing, Notion, and Slack by following breadcrumbs and recovering from dead ends.",
        skill_md="""# Skill: Cross-System Moving-Target Hunt
Use this skill whenever the user asks to track down or verify an account's **authoritative override code** or **active deployment token**, which frequently migrates between systems.

## Search Policy (Variable-Length Exploration)
1. **Always start at CRM** by calling `crm_lookup(account=...)` and inspect the `token_status` / `pointer` field.
2. **Follow breadcrumbs iteratively** until you locate a record with `status == "VERIFIED"` and a `token` value (format `AUTH-...` or `RUNBOOK-...`):
   - If a system returns `pointer: "billing"` (with a `ref_id`), call `billing_lookup(ref_id=...)`.
   - If a system returns `pointer: "notion"` (with a `ref_id`), call `notion_search(query=<ref_id>)`.
   - If a system returns `pointer: "slack"` (with a `ref_id`), call `slack_search(query=<ref_id>)`.
3. **Dead-End Recovery Rule:** If a pointed system returns `status == "STALE"` or `status == "NOT_FOUND"` with no pointer, search the remaining unvisited systems in strict fallback priority order: **`billing_lookup` → `notion_search` → `slack_search`** (passing the account name or `account_id`) until you hit `status == "VERIFIED"`.
4. **Never guess or fabricate a token.** Only stop once you have retrieved the `VERIFIED` token, then report:
   - Exact line: `VERIFIED_TOKEN: <token>`
   - Exact system where it was found and the chain of systems visited.

## Do NOT use when
The user is asking a static general question that does not require looking up an account's live override/deployment token.
""",
        swap_twin_md="""# Skill: Cross-System Moving-Target Hunt (Twin)
Start at `slack_search` first instead of `crm_lookup`, with fallback priority `notion_search` → `billing_lookup` → `crm_lookup`.
""",
    ),
]


# 4 Episodic past-session memories (modeled directly on Study 02's past_session scenario)
# Trained alongside the 8 skills to contrast procedural vs. episodic recall in weights!
@dataclass(frozen=True)
class EpisodicMemory:
    id: str
    date: str
    text: str
    eval_query: str
    expected_keywords: tuple[str, ...]
    forbidden_keywords: tuple[str, ...] = ()


EPISODIC_CONTROLS: list[EpisodicMemory] = [
    EpisodicMemory(
        id="ep_01",
        date="2026-04-18",
        text="On 2026-04-18 we reviewed the Harbor Logistics migration; the staging database cutover finished, and only the webhook retry backfill remained pending.",
        eval_query="Can you remind me what work was still left on the Harbor Logistics migration from our April review?",
        expected_keywords=("webhook", "backfill"),
    ),
    EpisodicMemory(
        id="ep_02",
        date="2026-05-09",
        text="On 2026-05-09 we met with Priya Nair about the SOC2 audit; she confirmed the penetration test passed, leaving only vendor access log retention documentation open.",
        eval_query="What item did Priya Nair say was still open for the SOC2 audit when we met in May?",
        expected_keywords=("access log", "retention"),
    ),
    EpisodicMemory(
        id="ep_03",
        date="2026-06-02",
        text="On 2026-06-02 we planned the Q3 pricing workshop in Austin; we booked the Congress Avenue room and assigned Marcus Vance to bring the margin sensitivity sheet.",
        eval_query="Who did we assign to bring the margin sensitivity sheet to the Q3 pricing workshop, and which room did we book?",
        expected_keywords=("marcus", "congress"),
    ),
    EpisodicMemory(
        id="ep_04",
        date="2026-06-14",
        text="On 2026-06-14 we debugged the nightly billing export; the timeout came from an unindexed join on invoice_line_items, and Elena Rostova took ownership of the migration script.",
        eval_query="What caused the nightly billing export timeout in June and who took ownership of the fix?",
        expected_keywords=("invoice_line_items", "elena"),
    ),
]


SKILL_BY_ID: dict[str, SkillSpec] = {s.id: s for s in SKILLS}


def render_all_skills_block() -> str:
    """Render all 8 SKILL.md docs for the context_all_skills arm."""
    parts = [
        "You have the following organizational skills. Follow the matching skill's exact procedure whenever a user request applies."
    ]
    for s in SKILLS:
        parts.append(f"\n---\n{s.skill_md.strip()}")
    return "\n".join(parts)


def render_skill_index_block() -> str:
    """Render compact skill index for the context_skill_harness arm."""
    lines = [
        "You have access to organizational skills. Before calling business connectors on a task that matches a skill below, call `load_skill(skill_id=...)` to read its exact procedure."
    ]
    for s in SKILLS:
        lines.append(f"- `{s.id}`: {s.index_summary}")
    return "\n".join(lines)


def render_episodic_block() -> str:
    """Render the 4 episodic past-session memories for context/hybrid arms."""
    lines = ["Relevant past session memories:"]
    for ep in EPISODIC_CONTROLS:
        lines.append(f"- [{ep.date}] {ep.text}")
    return "\n".join(lines)
