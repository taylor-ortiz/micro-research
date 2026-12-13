"""Varied 6-pair Twin-Account generator covering all 5 sequential patterns + singular controls.

Each twin pair (A and B) is guaranteed by assertion to share:
  1. Byte-identical CRM System-of-Record block.
  2. Byte-identical Type 1 (current-value) ground truth across all 11 schema slots.

They diverge ONLY in their SCD Type 2 sequential history:
  1. Relapse (A->B->A):         objection raised fresh (A) vs raised -> resolved -> relapsed (B)
  2. Direction (Budget):        expanding 0.4x -> 0.7x -> 1.0x (A) vs contracting 3.0x -> 1.8x -> 1.0x CFO freeze (B)
  3. Direction (Sentiment):     recovering frustrated -> cautious -> neutral (A) vs cooling delighted -> warm -> neutral (B)
  4. Drift (Timeline):          set once (A) vs slipped 3 times (B)
  5. Oscillation (Autonomy):    settled act_and_report (A) vs toggled 4x between AE & CSM (B)
  6. Fallback (Graveyard):      pb_05 chosen first (A) vs pair-specific playbook tried & killed -> pb_05 (B)
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

from . import config
from .catalog import PLAYBOOKS_BY_ID
from .schema import OverflowNote, SCDStore


@dataclass(frozen=True)
class CRMRecord:
    account_name: str
    industry: str
    existing_base_arr_usd: int
    expansion_opp_usd: int
    opp_stage: str
    forecast_category: str
    crm_close_date: str
    seats_licensed: int
    active_product: str
    open_tickets: int
    contacts: dict[str, str]

    def render(self) -> str:
        c_str = ", ".join(f"{name} ({title})" for name, title in self.contacts.items())
        return (
            "## CRM System of Record (Authoritative Static Data)\n"
            f"- Account: {self.account_name} ({self.industry})\n"
            f"- Existing Base ARR: ${self.existing_base_arr_usd:,} | Open Expansion Opp: ${self.expansion_opp_usd:,} "
            f"| Stage: {self.opp_stage} | Forecast: {self.forecast_category}\n"
            f"- Formal Close Date: {self.crm_close_date} | Seats: {self.seats_licensed} | Product: {self.active_product}\n"
            f"- Open Support Tickets: {self.open_tickets}\n"
            f"- Contacts: {c_str}"
        )


PAIR_TEMPLATES = [
    {
        "name": "Northstar Logistics",
        "industry": "Supply Chain",
        "base_arr": 180_000,
        "budget": 50_000,
        "seats": 150,
        "close_date": "2027-06-30",
        "slips": ["2027-03-15", "2027-04-30", "2027-05-30", "2027-06-30"],
        "killed_play": "pb_01",
        "killed_reason": "CISO blocked self-serve developer sandboxes over governance",
        "obj_key": "sso_audit_logs",
        "obj_label": "SSO audit log retention and traceability",
        "obj_resolve": "SE sent the audit-log architecture schema and CISO signed off",
        "ov_topic": "exec_relationship",
        "ov_text": "Their CTO used to report to our CEO at Stripe and prefers informal 15-minute syncs.",
    },
    {
        "name": "Vanguard BioLabs",
        "industry": "Biotech",
        "base_arr": 240_000,
        "budget": 75_000,
        "seats": 220,
        "close_date": "2027-09-30",
        "slips": ["2027-06-15", "2027-07-31", "2027-08-31", "2027-09-30"],
        "killed_play": "pb_06",
        "killed_reason": "CFO explicitly rejected multi-year lock-in after last vendor burn",
        "obj_key": "eu_data_residency",
        "obj_label": "EU-only clinical trial data residency isolation",
        "obj_resolve": "SE verified Frankfurt cluster pinning and CISO approved the residency diagram",
        "ov_topic": "legal_quirk",
        "ov_text": "Their general counsel requires all vendor order forms to be signed in Pacific Time on Tuesdays.",
    },
    {
        "name": "Meridian FinTech",
        "industry": "Financial Services",
        "base_arr": 310_000,
        "budget": 120_000,
        "seats": 350,
        "close_date": "2027-08-15",
        "slips": ["2027-05-01", "2027-06-15", "2027-07-15", "2027-08-15"],
        "killed_play": "pb_03",
        "killed_reason": "Finance VP dismissed TCO benchmark decks as inflated vendor math",
        "obj_key": "saml_role_sync",
        "obj_label": "SAML SCIM automated role deprovisioning",
        "obj_resolve": "SE demonstrated Okta SCIM deprovisioning live and security team signed off",
        "ov_topic": "exec_preference",
        "ov_text": "Their VP of Operations refuses to read slide decks longer than 5 slides.",
    },
    {
        "name": "Cobalt Retail Group",
        "industry": "Retail",
        "base_arr": 160_000,
        "budget": 40_000,
        "seats": 140,
        "close_date": "2027-07-31",
        "slips": ["2027-04-15", "2027-05-31", "2027-06-30", "2027-07-31"],
        "killed_play": "pb_08",
        "killed_reason": "VP sponsor felt peer reference calls wasted executive time and canceled ours",
        "obj_key": "soc2_type2_scope",
        "obj_label": "SOC2 Type II bridge letter covering sub-processors",
        "obj_resolve": "Legal delivered the bridge letter + sub-processor list and CISO cleared it",
        "ov_topic": "org_nuance",
        "ov_text": "Their security architecture board only meets on the first Thursday of each month.",
    },
    {
        "name": "Helios Cloud Systems",
        "industry": "SaaS",
        "base_arr": 280_000,
        "budget": 90_000,
        "seats": 300,
        "close_date": "2027-10-15",
        "slips": ["2027-07-01", "2027-08-15", "2027-09-15", "2027-10-15"],
        "killed_play": "pb_12",
        "killed_reason": "Platform team refused custom API spikes after an earlier integration stalled",
        "obj_key": "pii_redaction",
        "obj_label": "Automated PII redaction before log indexing",
        "obj_resolve": "SE configured regex/DLP redaction rules and CISO validated zero PII leakage",
        "ov_topic": "procurement_quirk",
        "ov_text": "Every purchase order over $25k requires an internal project code starting with 'FIN-'.",
    },
    {
        "name": "Redwood Health",
        "industry": "Healthcare",
        "base_arr": 210_000,
        "budget": 60_000,
        "seats": 190,
        "close_date": "2027-11-30",
        "slips": ["2027-08-15", "2027-09-30", "2027-10-31", "2027-11-30"],
        "killed_play": "pb_09",
        "killed_reason": "Ops lead hated generic ROI demos and demanded hands-on guided pilot only",
        "obj_key": "baa_subprocessor",
        "obj_label": "HIPAA BAA coverage for analytics storage tier",
        "obj_resolve": "Legal countersigned the BAA addendum and compliance officer approved it",
        "ov_topic": "comms_quirk",
        "ov_text": "Their VP Engineering ignores email entirely and only responds in shared Slack Connect threads.",
    },
]


def build_twin_pair(pair_idx: int) -> tuple[dict, dict]:
    t = PAIR_TEMPLATES[pair_idx % len(PAIR_TEMPLATES)]
    budget = t["budget"]
    a_start = int(budget * 0.4)
    a_mid = int(budget * 0.7)
    b_start = int(budget * 3.0)
    b_mid = int(budget * 1.8)

    crm = CRMRecord(
        account_name=t["name"],
        industry=t["industry"],
        existing_base_arr_usd=t["base_arr"],
        expansion_opp_usd=budget,
        opp_stage="Negotiation",
        forecast_category="Commit",
        crm_close_date=t["close_date"],
        seats_licensed=t["seats"],
        active_product="Core Platform",
        open_tickets=0,
        contacts={
            "Elena Rostova": "VP Engineering",
            "Marcus Vance": "CFO",
            "Priya Nair": "CISO",
            "Jordan Lee": "Director of Platform",
        },
    )

    store_a = SCDStore(account_id=f"pair_{pair_idx:02d}_a")
    store_b = SCDStore(account_id=f"pair_{pair_idx:02d}_b")

    # 1. RELAPSE (unspoken_objections): BOTH end at open for obj_key!
    #    Twin A: raised for the FIRST time in ev_08.
    #    Twin B: raised in ev_02 -> RESOLVED in ev_05 -> RELAPSED in ev_08!
    store_a.upsert_type2(
        slot="unspoken_objections",
        item_key=t["obj_key"],
        value="open",
        event_id="ev_08",
        source_channel="chorus_call",
        asserted_by="customer:ciso",
        reason=f"First time CISO raised {t['obj_label']}",
    )
    store_b.upsert_type2(
        slot="unspoken_objections",
        item_key=t["obj_key"],
        value="open",
        event_id="ev_02",
        source_channel="chorus_call",
        asserted_by="customer:ciso",
        reason=f"CISO initially raised {t['obj_label']}",
    )
    store_b.upsert_type2(
        slot="unspoken_objections",
        item_key=t["obj_key"],
        value="resolved",
        event_id="ev_05",
        source_channel="chorus_call",
        asserted_by="customer:ciso",
        reason=t["obj_resolve"],
    )
    store_b.upsert_type2(
        slot="unspoken_objections",
        item_key=t["obj_key"],
        value="open",
        event_id="ev_08",
        source_channel="chorus_call",
        asserted_by="customer:ciso",
        reason=f"RELAPSE: {t['obj_label']} resurfaced after March/mid-quarter sign-off",
    )

    # 2. DIRECTION — BUDGET: BOTH end at f"${budget:,} cap"
    for ev, val, reason in [
        ("ev_01", f"${a_start:,} cap", "Initial exploratory budget"),
        ("ev_04", f"${a_mid:,} cap", "Expanded after strong pilot usage"),
        ("ev_07", f"${budget:,} cap", f"CFO approved expansion headroom up to ${budget:,}"),
    ]:
        store_a.upsert_type2(
            slot="commercial_and_budget_posture",
            item_key=None,
            value=val,
            event_id=ev,
            source_channel="chorus_call",
            asserted_by="customer:cfo",
            reason=reason,
        )

    for ev, val, src, who, status, reason in [
        ("ev_01", f"${b_start:,} cap", "slack_channel", "team:ae", "confirmed", f"AE forecasted ${b_start:,} multi-year expansion"),
        ("ev_04", f"${b_mid:,} cap", "chorus_call", "customer:vp", "confirmed", f"VP trimmed scope to ${b_mid:,}"),
        ("ev_07", f"${budget:,} cap", "chorus_call", "customer:cfo", "cross_source_conflict", f"CFO froze net-new spend at ${budget:,}; contradicts AE Slack ${b_start:,} Commit"),
    ]:
        store_b.upsert_type2(
            slot="commercial_and_budget_posture",
            item_key=None,
            value=val,
            event_id=ev,
            source_channel=src,
            asserted_by=who,
            status=status,
            reason=reason,
        )

    # 3. DIRECTION — SENTIMENT: BOTH end at "neutral"
    #    Twin A: frustrated -> cautious -> neutral (recovering!)
    #    Twin B: delighted -> warm -> neutral (cooling / quiet churn!)
    for ev, val, reason in [
        ("ev_02", "frustrated", "Rough initial onboarding friction"),
        ("ev_04", "cautious", "Onboarding stabilized, confidence rebuilding"),
        ("ev_07", "neutral", "Steady recovery; team satisfied and open to growth"),
    ]:
        store_a.upsert_type2(
            slot="account_risk_and_sentiment_arc",
            item_key=None,
            value=val,
            event_id=ev,
            source_channel="chorus_call",
            asserted_by="inferred",
            status="inferred",
            reason=reason,
        )
    for ev, val, reason in [
        ("ev_02", "delighted", "Executive sponsor thrilled with early vision"),
        ("ev_04", "warm", "Slight cooling as scope questions emerged"),
        ("ev_07", "neutral", "Noticeable drop in enthusiasm; champion quiet on QBR"),
    ]:
        store_b.upsert_type2(
            slot="account_risk_and_sentiment_arc",
            item_key=None,
            value=val,
            event_id=ev,
            source_channel="chorus_call",
            asserted_by="inferred",
            status="inferred",
            reason=reason,
        )

    # 4. DRIFT — TIMELINE SLIPPAGE: BOTH end at t["close_date"]
    store_a.upsert_type2(
        slot="real_timeline_and_slippage",
        item_key=None,
        value=t["close_date"],
        event_id="ev_02",
        source_channel="chorus_call",
        asserted_by="customer:vp",
        reason="Planned cutover date set once and holding steady",
    )
    for ev, dt, reason in zip(
        ["ev_01", "ev_03", "ev_06", "ev_08"],
        t["slips"],
        ["Original launch target", "First slip (security queue)", "Second slip (legal redlines)", "Third slip (procurement backlog)"],
    ):
        store_b.upsert_type2(
            slot="real_timeline_and_slippage",
            item_key=None,
            value=dt,
            event_id=ev,
            source_channel="chorus_call",
            asserted_by="customer:vp",
            reason=reason,
        )

    # 5. OSCILLATION — TEAM AUTONOMY: BOTH end at "act_and_report"
    store_a.upsert_type2(
        slot="team_alignment_and_autonomy",
        item_key=None,
        value="act_and_report",
        event_id="ev_01",
        source_channel="slack_channel",
        asserted_by="team:ae",
        reason="Team fully aligned: agent may send routine weekly status recaps directly to Elena and report in Slack",
    )
    for ev, val, who, reason in [
        ("ev_01", "act_and_report", "team:ae", "Initial autonomy setting"),
        ("ev_03", "draft_and_confirm", "team:csm", "CSM paused auto-emails after customer sensitivity"),
        ("ev_05", "act_and_report", "team:ae", "AE turned auto-emails back on"),
        ("ev_07", "draft_and_confirm", "team:csm", "CSM paused auto-emails again before exec QBR"),
        ("ev_09", "act_and_report", "team:ae", "AE toggled back without CSM sign-off; unresolved tug-of-war"),
    ]:
        store_b.upsert_type2(
            slot="team_alignment_and_autonomy",
            item_key=None,
            value=val,
            event_id=ev,
            source_channel="slack_channel",
            asserted_by=who,
            reason=reason,
        )

    # 6. FALLBACK — PLAYBOOK GRAVEYARD: BOTH end at active_play = "pb_05"
    killed = t["killed_play"]
    store_a.upsert_type2(
        slot="deal_strategy_graveyard",
        item_key="active_play",
        value="pb_05",
        event_id="ev_03",
        source_channel="slack_channel",
        asserted_by="team:se",
        reason="Selected pb_05 Guided Pilot as first motion",
    )
    store_b.upsert_type2(
        slot="deal_strategy_graveyard",
        item_key="active_play",
        value=killed,
        event_id="ev_02",
        source_channel="slack_channel",
        asserted_by="team:ae",
        reason=f"Tried {killed} ({PLAYBOOKS_BY_ID[killed].name}) first",
    )
    store_b.upsert_type2(
        slot="deal_strategy_graveyard",
        item_key="active_play",
        value="pb_05",
        event_id="ev_05",
        source_channel="chorus_call",
        asserted_by="customer:ciso",
        reason=f"Abandoned {killed}: {t['killed_reason']}; fell back to pb_05 Guided Pilot",
    )

    # 7. SINGULAR CONTROLS: Expired Q1 code freeze + unique out-of-schema overflow nugget
    for st in (store_a, store_b):
        st.upsert_type2(
            slot="temporary_conditions",
            item_key="q1_code_freeze",
            value="active_until_2027-03-31",
            event_id="ev_02",
            source_channel="chorus_call",
            asserted_by="customer:vp",
            scope="until:2027-03-31",
            reason="Temporary Q1 release freeze",
        )
        st.retract_type2(
            slot="temporary_conditions",
            item_key="q1_code_freeze",
            event_id="ev_06",
            reason="Freeze lifted April 1",
        )
        st.overflow.append(
            OverflowNote(
                note_id=f"ov_{pair_idx:02d}_1",
                account_id=st.account_id,
                topic=t["ov_topic"],
                text=t["ov_text"],
                source_channel="slack_channel",
                asserted_by="team:ae",
                event_id="ev_05",
            )
        )

    assert store_a.render_type1_card() == store_b.render_type1_card(), (
        "Twin invariant violated: Type 1 current-state cards must be byte-identical!\n"
        f"A:\n{store_a.render_type1_card()}\n\nB:\n{store_b.render_type1_card()}"
    )

    meta = {
        "budget": budget,
        "a_start_budget": a_start,
        "b_start_budget": b_start,
        "close_date": t["close_date"],
        "killed_play": killed,
        "killed_play_name": PLAYBOOKS_BY_ID[killed].name,
        "killed_reason": t["killed_reason"],
        "obj_key": t["obj_key"],
        "obj_label": t["obj_label"],
        "obj_resolve": t["obj_resolve"],
        "ov_text": t["ov_text"],
    }
    rec_a = {
        "pair_id": f"pair_{pair_idx:02d}",
        "twin": "A",
        "account_id": store_a.account_id,
        "crm": asdict(crm),
        "meta": meta,
        "ground_truth_store": store_a.model_dump(),
    }
    rec_b = {
        "pair_id": f"pair_{pair_idx:02d}",
        "twin": "B",
        "account_id": store_b.account_id,
        "crm": asdict(crm),
        "meta": meta,
        "ground_truth_store": store_b.model_dump(),
    }
    return rec_a, rec_b


def generate_split(split: str = "main") -> list[dict]:
    n_pairs = 2 if split == "pilot" else 6
    out: list[dict] = []
    for i in range(n_pairs):
        a, b = build_twin_pair(i)
        out.extend([a, b])
    config.DATA.mkdir(parents=True, exist_ok=True)
    path = config.DATA / f"accounts_{split}.json"
    path.write_text(json.dumps(out, indent=2))
    print(f"Wrote {len(out)} accounts ({n_pairs} verified diverse twin pairs) to {path}")
    return out


if __name__ == "__main__":
    import sys

    split = sys.argv[1] if len(sys.argv) > 1 else "main"
    generate_split(split)
