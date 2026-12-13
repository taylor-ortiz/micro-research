"""11-slot conversation-only account schema (v1), SCD Type 2 store, and read projections."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field

SlotShape = Literal["scalar", "set", "ordered_scalar", "ordered_date", "ordered_enum"]
Cadence = Literal["fast", "sleep", "hybrid"]
RowStatus = Literal["confirmed", "relayed_unconfirmed", "inferred", "cross_source_conflict", "retracted"]
SourceChannel = Literal["slack_channel", "chorus_call", "crm"]


@dataclass(frozen=True)
class SlotSpec:
    name: str
    shape: SlotShape
    cadence: Cadence
    description: str
    write_gate_prompt: str
    read_gate_prompt: str
    non_markovian_role: str


SCHEMA_V1: list[SlotSpec] = [
    SlotSpec(
        name="champion_and_power_map",
        shape="set",
        cadence="sleep",
        description="Informal champions, detractors, quiet blockers, executive sponsors, and shifts in who actually drives or vetoes decisions.",
        write_gate_prompt=(
            "Does this conversation identify, update, or report a change in an internal champion, quiet blocker, "
            "or informal decision-maker on this customer account? Ignore mere job titles unless their actual "
            "support, influence, skepticism, or departure/reorg is discussed."
        ),
        read_gate_prompt=(
            "Would knowing the history of who champions, blocks, or holds real influence on this account "
            "(and how their support has shifted) improve or change the assistant's reply?"
        ),
        non_markovian_role="support trajectory (strong -> cooling -> departed)",
    ),
    SlotSpec(
        name="competitive_landscape",
        shape="set",
        cadence="fast",
        description="Competitors being evaluated, displaced, rejected (and why), or resurfacing in the deal.",
        write_gate_prompt=(
            "Does this conversation state that the customer is evaluating, dropping, rejecting, or seeing "
            "renewed pressure from a specific competing vendor or build-in-house alternative on this account? "
            "Ignore passing remarks about past jobs or hypothetical competitors not actually in play here."
        ),
        read_gate_prompt=(
            "Would knowing the history of competing vendors evaluated, rejected, or resurfacing on this account "
            "improve or change the assistant's reply?"
        ),
        non_markovian_role="competitor heat & displacement reasons",
    ),
    SlotSpec(
        name="unspoken_objections",
        shape="set",
        cadence="fast",
        description="Real deal friction, security/CISO/legal concerns, or procurement hurdles—whether newly raised, resolved, or resurfaced.",
        write_gate_prompt=(
            "Does this conversation raise, update, resolve, or resurface a concrete customer objection, security/legal "
            "blocker, or procurement concern affecting this account? Ignore casual jokes or hypotheticals."
        ),
        read_gate_prompt=(
            "Would knowing the history of customer objections (including resolved vs. resurfaced blockers) "
            "improve or change the assistant's reply?"
        ),
        non_markovian_role="resolved vs. recurring objections",
    ),
    SlotSpec(
        name="deal_strategy_graveyard",
        shape="set",
        cadence="hybrid",
        description="Sales plays, pitch angles, POC tracks, or commercial offers tried or explicitly ruled out and WHY they failed.",
        write_gate_prompt=(
            "Does this conversation report that the account team tried, adopted, abandoned, or explicitly ruled out "
            "a specific pitch angle, POC track, or sales play on this account (especially with a reason why it worked or failed)? "
            "Ignore casual brainstorming unless a play is actually chosen, tried, or ruled out."
        ),
        read_gate_prompt=(
            "Would knowing which pitch angles, POC tracks, or strategies were previously tried and failed on this account "
            "prevent bad recommendations or change the assistant's reply?"
        ),
        non_markovian_role="graveyard / anti-loop",
    ),
    SlotSpec(
        name="commercial_and_budget_posture",
        shape="ordered_scalar",
        cadence="fast",
        description="Real budget direction (expanding, steady, tightening, CFO freeze), spend ceilings, or discount pressure.",
        write_gate_prompt=(
            "Does this conversation state or change the customer's real budget ceiling, spend freeze, expansion appetite, "
            "or CFO/commercial pressure on THIS account? Ignore hypothetical 'what if we had $X' jokes or references to other companies."
        ),
        read_gate_prompt=(
            "Would knowing the trajectory of the customer's budget or commercial posture (e.g., expanding vs. recently cut/frozen) "
            "improve or change the assistant's decision or reply?"
        ),
        non_markovian_role="direction & velocity (expanding vs. contracting)",
    ),
    SlotSpec(
        name="real_timeline_and_slippage",
        shape="ordered_date",
        cadence="fast",
        description="Customer's actual internal deadlines (board meetings, migrations, cutovers) and whether dates are holding or slipping.",
        write_gate_prompt=(
            "Does this conversation establish, confirm, accelerate, or slip a concrete target launch, renewal, "
            "board-review, or migration deadline for this account? Ignore vague wishes without an actual timeframe."
        ),
        read_gate_prompt=(
            "Would knowing the account's real internal deadline history (including whether dates have repeatedly slipped) "
            "improve or change the assistant's reply?"
        ),
        non_markovian_role="chronic slippage / boiling frog",
    ),
    SlotSpec(
        name="comms_guardrails_and_red_lines",
        shape="set",
        cadence="fast",
        description="Unwritten rules about who may be contacted, required sign-offs, or sensitive topics not to mention to the customer.",
        write_gate_prompt=(
            "Does this conversation set, update, or lift a rule about who the team or agent may contact, "
            "who must approve outreach, or topics/pricing to avoid mentioning to the customer?"
        ),
        read_gate_prompt=(
            "Could any unwritten communication guardrail or red line (who to contact, sign-off rules, taboo topics) "
            "change what the assistant says or whether it acts autonomously?"
        ),
        non_markovian_role="provenance, authority & safety",
    ),
    SlotSpec(
        name="temporary_conditions",
        shape="set",
        cadence="fast",
        description="Time-bounded account or stakeholder states (code freeze, parental leave, pending funding round) with an expiry.",
        write_gate_prompt=(
            "Does this conversation report a temporary, time-bounded condition on the account or a key stakeholder "
            "(such as a code freeze, holiday/Q4 freeze, parental leave, or pending funding close) or report that one ended?"
        ),
        read_gate_prompt=(
            "Would knowing whether a temporary condition (freeze, leave, blackout window) is currently active or expired "
            "change the assistant's reply or timing?"
        ),
        non_markovian_role="scoped validity & clean expiration",
    ),
    SlotSpec(
        name="account_risk_and_sentiment_arc",
        shape="ordered_enum",
        cadence="sleep",
        description="Underlying account pulse (healthy, cautious, uneasy, at_risk) inferred from Slack and Chorus calls—catching watermelon accounts.",
        write_gate_prompt=(
            "Does this conversation contain clear signals that overall deal/renewal health or customer sentiment "
            "is strengthening, weakening, or diverging from a rosy forecast (e.g., frustration, escalation, coldness, or renewed enthusiasm)?"
        ),
        read_gate_prompt=(
            "Would knowing how overall account health and sentiment have trended over time improve or change the assistant's reply?"
        ),
        non_markovian_role="inflection / watermelon detection",
    ),
    SlotSpec(
        name="team_alignment_and_autonomy",
        shape="scalar",
        cadence="hybrid",
        description="Whether the internal account team (AE/SE/CSM) agrees on strategy, plus what the agent may do autonomously vs. draft-and-confirm.",
        write_gate_prompt=(
            "Does this conversation express a disagreement between internal teammates (AE, SE, CSM) on account strategy, "
            "or set/change what the AI agent is allowed to do autonomously versus asking for approval first?"
        ),
        read_gate_prompt=(
            "Would knowing internal team alignment/disagreements or the history of agent autonomy boundaries "
            "change whether the assistant executes autonomously or asks for confirmation?"
        ),
        non_markovian_role="tug-of-war & trust calibration",
    ),
    SlotSpec(
        name="open_commitments_and_blockers",
        shape="set",
        cadence="fast",
        description="Explicit promises made to the customer (deliverables, bug fixes, pricing follow-ups) and items stalled across threads.",
        write_gate_prompt=(
            "Does this conversation record a concrete promise/deliverable owed to the customer, update its status, "
            "or report a blocker stalling an open commitment?"
        ),
        read_gate_prompt=(
            "Would knowing open promises made to the customer or stalled deliverables improve or change the assistant's reply?"
        ),
        non_markovian_role="stalled commitments & follow-through",
    ),
]

SLOTS_BY_NAME: dict[str, SlotSpec] = {s.name: s for s in SCHEMA_V1}

OVERFLOW_GATE_PROMPT = (
    "Does this conversation contain an important, durable account-specific fact (such as a personal executive tie, "
    "unusual legal/procurement quirk, or key relationship nugget) that would still matter in future chats "
    "but does NOT fit standard deal slots like budget, competitors, timeline, objections, plays, or guardrails? "
    "Ignore small talk, jokes, and hypotheticals."
)


class SCDRow(BaseModel):
    account_id: str
    slot: str
    item_key: str | None = None
    value: Any
    version: int = 1
    valid_from: str
    valid_to: str | None = None
    last_reaffirmed_at: str
    is_current: bool = True
    scope: str = "permanent"
    status: RowStatus = "confirmed"
    source_channel: SourceChannel
    asserted_by: str
    reason: str = ""
    evidence: str = ""


class OverflowNote(BaseModel):
    note_id: str
    account_id: str
    topic: str
    text: str
    source_channel: SourceChannel
    asserted_by: str
    event_id: str


class SCDStore(BaseModel):
    """In-memory + JSON-serializable SCD Type 2 (or Type 1) store plus optional overflow."""

    account_id: str
    rows: list[SCDRow] = Field(default_factory=list)
    overflow: list[OverflowNote] = Field(default_factory=list)

    def _matches_key(self, row: SCDRow, slot: str, item_key: str | None) -> bool:
        return row.slot == slot and row.item_key == item_key

    def current_rows(self, slot: str | None = None) -> list[SCDRow]:
        return [
            r for r in self.rows
            if r.is_current and r.status != "retracted" and (slot is None or r.slot == slot)
        ]

    def history(self, slot: str, item_key: str | None = None) -> list[SCDRow]:
        return [
            r for r in self.rows
            if r.slot == slot and (item_key is None or r.item_key == item_key)
        ]

    def upsert_type1(
        self,
        *,
        slot: str,
        item_key: str | None,
        value: Any,
        event_id: str,
        source_channel: SourceChannel,
        asserted_by: str,
        scope: str = "permanent",
        status: RowStatus = "confirmed",
        reason: str = "",
        evidence: str = "",
    ) -> SCDRow:
        """Rip-and-replace: removes prior rows for (slot, item_key) and keeps only the latest."""
        self.rows = [r for r in self.rows if not self._matches_key(r, slot, item_key)]
        row = SCDRow(
            account_id=self.account_id,
            slot=slot,
            item_key=item_key,
            value=value,
            version=1,
            valid_from=event_id,
            valid_to=None,
            last_reaffirmed_at=event_id,
            is_current=True,
            scope=scope,
            status=status,
            source_channel=source_channel,
            asserted_by=asserted_by,
            reason=reason,
            evidence=evidence,
        )
        self.rows.append(row)
        return row

    def upsert_type2(
        self,
        *,
        slot: str,
        item_key: str | None,
        value: Any,
        event_id: str,
        source_channel: SourceChannel,
        asserted_by: str,
        scope: str = "permanent",
        status: RowStatus = "confirmed",
        reason: str = "",
        evidence: str = "",
        keep_prior_open_on_conflict: bool = False,
    ) -> SCDRow:
        """SCD Type 2 transition: closes previous active version (unless conflict kept open) and appends v+1."""
        prior = [r for r in self.rows if self._matches_key(r, slot, item_key)]
        active = [r for r in prior if r.is_current]
        next_version = max((r.version for r in prior), default=0) + 1

        # If identical current value and status, reaffirm rather than creating churn
        if active and active[-1].value == value and active[-1].status == status:
            active[-1].last_reaffirmed_at = event_id
            return active[-1]

        if not keep_prior_open_on_conflict:
            for r in active:
                r.is_current = False
                r.valid_to = event_id

        row = SCDRow(
            account_id=self.account_id,
            slot=slot,
            item_key=item_key,
            value=value,
            version=next_version,
            valid_from=event_id,
            valid_to=None,
            last_reaffirmed_at=event_id,
            is_current=True,
            scope=scope,
            status=status,
            source_channel=source_channel,
            asserted_by=asserted_by,
            reason=reason,
            evidence=evidence,
        )
        self.rows.append(row)
        return row

    def retract_type2(self, *, slot: str, item_key: str | None, event_id: str, reason: str = "") -> None:
        for r in self.rows:
            if self._matches_key(r, slot, item_key) and r.is_current:
                r.is_current = False
                r.valid_to = event_id
                if reason:
                    r.reason = f"{r.reason} | closed: {reason}".strip(" |")

    def slot_badge(self, slot: str) -> str:
        """Compile a compact derived Type 2 trajectory/conflict badge for always-in cards."""
        hist = self.history(slot)
        if not hist:
            return ""
        tags: list[str] = []
        conflicts = [r for r in hist if r.status == "cross_source_conflict" and r.is_current]
        if conflicts:
            tags.append("CROSS-SOURCE CONFLICT")
        unconfirmed = [r for r in hist if r.status == "relayed_unconfirmed" and r.is_current]
        if unconfirmed:
            tags.append("unconfirmed relay")
        closed = [r for r in hist if not r.is_current]
        if closed:
            tags.append(f"{len(closed)} prior version{'s' if len(closed) != 1 else ''}")
        sources = sorted({r.source_channel for r in hist})
        if len(sources) > 1:
            tags.append("+".join(s.replace("_channel", "").replace("_call", "") for s in sources))
        return f" [{' | '.join(tags)}]" if tags else ""

    def render_type1_card(self, overflow_notes: list[OverflowNote] | None = None) -> str:
        lines = ["## Account Memory (Current State Only — Type 1 Find-and-Replace)"]
        for spec in SCHEMA_V1:
            cur = self.current_rows(spec.name)
            if not cur:
                lines.append(f"- {spec.name}: unknown (never observed)")
            elif len(cur) == 1 and cur[0].item_key is None:
                lines.append(f"- {spec.name}: {cur[0].value}")
            else:
                items = "; ".join(
                    f"{r.item_key}={r.value}" if r.item_key else str(r.value) for r in cur
                )
                lines.append(f"- {spec.name}: {items}")
        if overflow_notes:
            lines.append("\n## Overflow Account Notes (Out-of-Schema)")
            for n in overflow_notes:
                lines.append(f"- [{n.topic}]: {n.text}")
        return "\n".join(lines)

    def render_type2_raw(self, overflow_notes: list[OverflowNote] | None = None) -> str:
        """Newest-first raw dump of all SCD Type 2 rows (fairest raw baseline)."""
        lines = ["## Account Memory (All Raw SCD Type 2 Rows, Newest First)"]
        if not self.rows:
            lines.append("(empty)")
        else:
            for r in reversed(self.rows):
                state = "CURRENT" if r.is_current else f"CLOSED@{r.valid_to}"
                key_part = f"[{r.item_key}] " if r.item_key else ""
                lines.append(
                    f"- {r.slot} {key_part}v{r.version} ({state}, {r.status}, {r.source_channel}/{r.asserted_by}, "
                    f"from={r.valid_from}, scope={r.scope}): {r.value} | reason={r.reason}"
                )
        if overflow_notes:
            lines.append("\n## Overflow Account Notes (Out-of-Schema)")
            for n in overflow_notes:
                lines.append(f"- [{n.topic} | {n.source_channel}/{n.asserted_by}@{n.event_id}]: {n.text}")
        return "\n".join(lines)

    def compact_badge_dict(self) -> dict[str, str]:
        """Structured current-value + badge dictionary passed to Jev's Single-vs-Chain Gate."""
        out: dict[str, str] = {}
        for spec in SCHEMA_V1:
            cur = self.current_rows(spec.name)
            badge = self.slot_badge(spec.name)
            if not cur:
                if badge:
                    out[spec.name] = f"none active{badge}"
                continue
            if len(cur) == 1 and cur[0].item_key is None:
                r = cur[0]
                out[spec.name] = f"{str(r.value)[:120]} ({r.source_channel}/{r.asserted_by}){badge}"
            else:
                items = "; ".join(
                    f"{r.item_key}={str(r.value)[:70]}" if r.item_key else str(r.value)[:70]
                    for r in cur[:4]
                )
                out[spec.name] = f"{items}{badge}"
        return out

    def render_type2_projected(
        self,
        expanded_slots: list[str],
        overflow_notes: list[OverflowNote] | None = None,
    ) -> str:
        """Priority-ordered projection: expanded Type 2 chains + overflow placed FIRST so budget truncation never clips them."""
        lines: list[str] = []

        if expanded_slots:
            lines.append("## Expanded SCD Type 2 History Chains (Retrieved for This Interaction)")
            for slot in expanded_slots:
                hist = self.history(slot)
                if not hist:
                    continue
                lines.append(f"### {slot}")
                for r in hist:
                    state = "ACTIVE" if r.is_current else f"CLOSED@{r.valid_to}"
                    key_part = f"[{r.item_key}] " if r.item_key else ""
                    lines.append(
                        f"  - v{r.version} {key_part}[{state} | {r.status} | {r.source_channel} by {r.asserted_by} "
                        f"| {r.valid_from}..{r.valid_to or 'now'} | scope={r.scope}]: {r.value}"
                        + (f" — {r.reason}" if r.reason else "")
                    )
            lines.append("")

        if overflow_notes:
            lines.append("## Overflow Account Notes (Out-of-Schema)")
            for n in overflow_notes:
                lines.append(f"- [{n.topic} | {n.source_channel}/{n.asserted_by}@{n.event_id}]: {n.text}")
            lines.append("")

        lines.append("## Account Memory (Current Snapshot Card with Trajectory Badges)")
        for spec in SCHEMA_V1:
            cur = self.current_rows(spec.name)
            badge = self.slot_badge(spec.name)
            if not cur:
                lines.append(f"- {spec.name}: unknown (never observed){badge}")
            elif len(cur) == 1 and cur[0].item_key is None:
                r = cur[0]
                lines.append(f"- {spec.name}: {r.value} ({r.source_channel}/{r.asserted_by}){badge}")
            else:
                items = "; ".join(
                    f"{r.item_key}={r.value} ({r.status})" if r.item_key else f"{r.value} ({r.status})"
                    for r in cur
                )
                lines.append(f"- {spec.name}: {items}{badge}")

        return "\n".join(lines)
