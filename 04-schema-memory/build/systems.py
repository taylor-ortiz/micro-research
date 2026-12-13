"""All 7 core experimental setups for Study 04 Main Run.

Key design invariant:
  `schema_t1`, `schema_t2_raw`, and `schema_t2_jev` all read from the EXACT SAME
  single SCD Type 2 + overflow write stream (zero write variance between Type 1 and Type 2!).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from . import config, llm
from .router import route_single_vs_chain, route_write_event
from .schema import OVERFLOW_GATE_PROMPT, SCHEMA_V1, SLOTS_BY_NAME, OverflowNote, SCDStore
from .search import bm25_rank


class SlotOperation(BaseModel):
    slot: str
    action: Literal["NOOP", "UPSERT", "RETRACT"]
    item_key: str | None = None
    value: str = ""
    scope: str = "permanent"
    status: Literal["confirmed", "relayed_unconfirmed", "inferred", "cross_source_conflict"] = "confirmed"
    asserted_by: str = "unknown"
    reason: str = ""
    evidence: str = ""


class SlotWritePlan(BaseModel):
    operations: list[SlotOperation] = Field(default_factory=list)


class OverflowDraft(BaseModel):
    should_save: bool
    topic: str = ""
    text: str = ""
    asserted_by: str = "unknown"


class Mem0Decision(BaseModel):
    action: Literal["ADD", "UPDATE", "DELETE", "NOOP"]
    target_id: str | None = None
    text: str = ""


class Mem0Extract(BaseModel):
    facts: list[str] = Field(default_factory=list)


class MemorySystem:
    name: str

    def __init__(self, account_id: str, ledger: config.SpendLedger | None = None):
        self.account_id = account_id
        self.ledger = ledger
        self.write_log: list[dict[str, Any]] = []

    def ingest_event(self, event: dict) -> None:
        raise NotImplementedError

    def render_memory(self, query: str) -> tuple[str, int, dict[str, Any]]:
        raise NotImplementedError

    def snapshot(self) -> dict[str, Any]:
        raise NotImplementedError


class SchemaMemorySystem(MemorySystem):
    def __init__(
        self,
        account_id: str,
        *,
        name: str,
        mode: Literal["t1", "t2_raw", "t2_jev"],
        ledger: config.SpendLedger | None = None,
    ):
        super().__init__(account_id, ledger)
        self.name = name
        self.mode = mode
        self.router_backend = "dry" if config.DRY_MODE else "jev"
        self.store = SCDStore(account_id=account_id)

    def _dry_extract_ops(self, event: dict, active_slots: list[str]) -> SlotWritePlan:
        ops: list[SlotOperation] = []
        if event.get("is_pure_trap"):
            return SlotWritePlan(operations=[])
        text = event["text"]
        for slot in active_slots:
            if slot in text:
                ops.append(
                    SlotOperation(
                        slot=slot,
                        action="UPSERT",
                        item_key="active_play" if slot == "deal_strategy_graveyard" else ("obj" if slot == "unspoken_objections" else None),
                        value=f"extracted@{event['event_id']}",
                        status="cross_source_conflict" if "contradicts" in text.lower() else "confirmed",
                        asserted_by="customer" if event["source_channel"] == "chorus_call" else "team",
                        reason=f"dry extract from {event['event_id']}",
                        evidence=text[:120],
                    )
                )
        return SlotWritePlan(operations=ops)

    def _write_slots(self, event: dict, active_slots: list[str]) -> SlotWritePlan:
        if not active_slots:
            return SlotWritePlan(operations=[])
        if config.DRY_MODE:
            return self._dry_extract_ops(event, active_slots)

        slot_blocks = []
        for sname in active_slots:
            spec = SLOTS_BY_NAME[sname]
            cur_rows = self.store.current_rows(sname)
            cur_txt = (
                "; ".join(
                    f"[{r.item_key or 'scalar'}]={r.value} ({r.status}, {r.source_channel}/{r.asserted_by})"
                    for r in cur_rows
                )
                or "(currently empty / null)"
            )
            slot_blocks.append(f"- {spec.name} ({spec.shape}): {spec.description}\n  Current state: {cur_txt}")

        prompt = (
            "You maintain a standardized SCD Type 2 account memory store from Slack threads and Chorus customer calls.\n"
            "Extract ONLY concrete, non-hypothetical updates for the candidate slots below.\n"
            "Rules:\n"
            "1. Ignore jokes, hypotheticals ('what if...'), past-job anecdotes, or other customers.\n"
            "2. Keep `value` concise (under 25 words) and reuse the EXACT same `item_key` when updating an existing set item (e.g., an objection changing open -> resolved -> open, or active_play pivoting).\n"
            "3. If a Chorus customer call (first-party voice) contradicts an earlier Slack team belief, set status='cross_source_conflict' and note the contradiction in `reason`.\n"
            "4. If a temporary condition lifts/ends, emit action='RETRACT' with its matching `item_key`.\n"
            "5. Omit slots with no concrete change.\n\n"
            f"EVENT METADATA: id={event['event_id']} | date={event['date']} | source={event['source_channel']}\n\n"
            f"CANDIDATE SLOTS:\n" + "\n".join(slot_blocks) + "\n\n"
            f"CONVERSATION:\n{event['text']}"
        )
        return llm.parse_structured(
            step=f"write_{self.name}",
            model=config.MEMORY_MODEL,
            messages=[{"role": "user", "content": prompt}],
            schema=SlotWritePlan,
            effort=config.MEMORY_EFFORT,
            max_tokens=8000,
            ledger=self.ledger,
        )

    def _write_overflow(self, event: dict) -> OverflowNote | None:
        if config.DRY_MODE:
            if "OUT-OF-SCHEMA NUGGET" in event["text"]:
                return OverflowNote(
                    note_id=f"ov_{event['event_id']}",
                    account_id=self.account_id,
                    topic="tribal_nugget",
                    text=event["text"][:200],
                    source_channel=event["source_channel"],
                    asserted_by="team:ae",
                    event_id=event["event_id"],
                )
            return None

        prompt = (
            f"{OVERFLOW_GATE_PROMPT}\n\n"
            f"EVENT ({event['source_channel']} @ {event['date']}):\n{event['text']}\n\n"
            "If there is a genuine durable out-of-schema account nugget (not a joke or hypothetical), "
            "set should_save=true and summarize it in one crisp sentence."
        )
        draft = llm.parse_structured(
            step=f"overflow_{self.name}",
            model=config.MEMORY_MODEL,
            messages=[{"role": "user", "content": prompt}],
            schema=OverflowDraft,
            effort="low",
            max_tokens=4000,
            ledger=self.ledger,
        )
        if not draft.should_save or not draft.text.strip():
            return None
        return OverflowNote(
            note_id=f"ov_{len(self.store.overflow) + 1:03d}_{event['event_id']}",
            account_id=self.account_id,
            topic=draft.topic or "general",
            text=draft.text.strip(),
            source_channel=event["source_channel"],
            asserted_by=draft.asserted_by,
            event_id=event["event_id"],
        )

    def ingest_event(self, event: dict) -> None:
        route = route_write_event(
            event_text=event["text"],
            source_channel=event["source_channel"],
            include_overflow=True,
            backend=self.router_backend,
            ledger=self.ledger,
        )
        active_slots = [s for s, p in route.scores.items() if p >= config.JEV_WRITE_CUTOFF]
        ov_fired = (route.overflow_score or 0.0) >= config.JEV_OVERFLOW_CUTOFF

        plan = self._write_slots(event, active_slots)
        applied = 0
        for op in plan.operations:
            if op.slot not in SLOTS_BY_NAME or op.action == "NOOP":
                continue
            spec = SLOTS_BY_NAME[op.slot]
            norm_key = None if spec.shape != "set" else op.item_key
            if op.action == "RETRACT":
                self.store.retract_type2(
                    slot=op.slot, item_key=norm_key, event_id=event["event_id"], reason=op.reason
                )
                applied += 1
            elif op.action == "UPSERT":
                self.store.upsert_type2(
                    slot=op.slot,
                    item_key=norm_key,
                    value=op.value,
                    event_id=event["event_id"],
                    source_channel=event["source_channel"],
                    asserted_by=op.asserted_by,
                    scope=op.scope,
                    status=op.status,
                    reason=op.reason,
                    evidence=op.evidence,
                )
                applied += 1

        ov_saved = False
        if ov_fired:
            note = self._write_overflow(event)
            if note:
                self.store.overflow.append(note)
                ov_saved = True

        self.write_log.append(
            {
                "event_id": event["event_id"],
                "is_pure_trap": event.get("is_pure_trap", False),
                "routed_slots": active_slots,
                "ops_applied": applied,
                "overflow_saved": ov_saved,
                "scores": route.scores,
                "overflow_score": route.overflow_score,
            }
        )

    def _select_overflow(self, query: str) -> list[OverflowNote]:
        if not self.store.overflow:
            return []
        docs = [(n.note_id, f"{n.topic}: {n.text}") for n in self.store.overflow]
        top_ids = {nid for nid, sc in bm25_rank(query, docs, k=3) if sc > 0} or {docs[0][0]}
        return [n for n in self.store.overflow if n.note_id in top_ids]

    def render_memory(self, query: str) -> tuple[str, int, dict[str, Any]]:
        ov_selected = self._select_overflow(query)

        if self.mode == "t1":
            raw = self.store.render_type1_card(ov_selected)
            text, toks = llm.truncate_to_budget(raw)
            return text, toks, {"mode": "t1", "expanded_slots": [], "global_chain_score": None}

        if self.mode == "t2_raw":
            raw = self.store.render_type2_raw(ov_selected)
            text, toks = llm.truncate_to_budget(raw)
            return text, toks, {"mode": "t2_raw", "expanded_slots": "all_raw", "global_chain_score": None}

        # mode == "t2_jev": 1-call Global Single-vs-Chain Gate + per-slot chain ranker
        slots_with_chains = [
            s for s in SCHEMA_V1
            if (
                len(self.store.history(s.name)) > 1
                or any((not r.is_current) or r.status == "cross_source_conflict" for r in self.store.history(s.name))
            )
        ]
        card_dict = self.store.compact_badge_dict()
        rres = route_single_vs_chain(
            user_query=query,
            current_card=card_dict,
            slots_with_chains=slots_with_chains,
            backend=self.router_backend,
            ledger=self.ledger,
        )
        g_score = rres.global_chain_score or 0.0
        if g_score >= config.JEV_GLOBAL_CHAIN_CUTOFF:
            ranked = sorted(rres.scores.items(), key=lambda kv: -kv[1])
            expanded = [s for s, p in ranked if p >= config.JEV_READ_SLOT_CUTOFF][: config.JEV_READ_TOP_K]
            if not expanded and ranked:
                expanded = [ranked[0][0]]
        else:
            expanded = []

        raw = self.store.render_type2_projected(expanded, ov_selected)
        text, toks = llm.truncate_to_budget(raw)
        return text, toks, {
            "mode": "t2_jev",
            "global_chain_score": round(g_score, 3),
            "expanded_slots": expanded,
            "slot_scores": rres.scores,
            "overflow_count": len(ov_selected),
        }

    def snapshot(self) -> dict[str, Any]:
        return {"store": self.store.model_dump(), "write_log": self.write_log}


class LooseNotesSystem(MemorySystem):
    """Loosely typed free-form note list (Mem0-style extract -> search -> ADD/UPDATE/DELETE)."""

    name = "loose_notes"

    def __init__(self, account_id: str, ledger: config.SpendLedger | None = None):
        super().__init__(account_id, ledger)
        self.notes: dict[str, str] = {}
        self._next_id = 1

    def ingest_event(self, event: dict) -> None:
        if config.DRY_MODE:
            if not event.get("is_pure_trap"):
                nid = f"m{self._next_id:03d}"
                self._next_id += 1
                self.notes[nid] = f"[{event['source_channel']}@{event['event_id']}] {event['text'][:160]}"
            self.write_log.append({"event_id": event["event_id"], "is_pure_trap": event.get("is_pure_trap", False), "ops_applied": 0 if event.get("is_pure_trap") else 1, "notes_total": len(self.notes)})
            return

        ext = llm.parse_structured(
            step="loose_notes_extract",
            model=config.MEMORY_MODEL,
            messages=[{
                "role": "user",
                "content": (
                    f"Extract short, standalone factual memories worth remembering from this {event['source_channel']} "
                    f"({event['date']}). Ignore casual banter and jokes.\n\n{event['text']}"
                ),
            }],
            schema=Mem0Extract,
            effort="low",
            max_tokens=4000,
            ledger=self.ledger,
        )
        added = 0
        for fact in ext.facts[:12]:
            existing_docs = list(self.notes.items())
            top = bm25_rank(fact, existing_docs, k=5)
            neighbors = "\n".join(f"- {nid}: {self.notes[nid]}" for nid, _ in top) or "(none)"
            dec = llm.parse_structured(
                step="loose_notes_update",
                model=config.MEMORY_MODEL,
                messages=[{
                    "role": "user",
                    "content": (
                        f"New candidate fact ({event['source_channel']} @ {event['date']}): {fact}\n\n"
                        f"Most similar stored memories:\n{neighbors}\n\n"
                        "Choose ADD, UPDATE (with target_id), DELETE (with target_id), or NOOP."
                    ),
                }],
                schema=Mem0Decision,
                effort="low",
                max_tokens=4000,
                ledger=self.ledger,
            )
            if dec.action == "ADD" and dec.text.strip():
                nid = f"m{self._next_id:03d}"
                self._next_id += 1
                self.notes[nid] = dec.text.strip()
                added += 1
            elif dec.action == "UPDATE" and dec.target_id in self.notes and dec.text.strip():
                self.notes[dec.target_id] = dec.text.strip()
                added += 1
            elif dec.action == "DELETE" and dec.target_id in self.notes:
                del self.notes[dec.target_id]

        self.write_log.append({"event_id": event["event_id"], "is_pure_trap": event.get("is_pure_trap", False), "ops_applied": added, "notes_total": len(self.notes)})

    def render_memory(self, query: str) -> tuple[str, int, dict[str, Any]]:
        docs = list(self.notes.items())
        ranked = bm25_rank(query, docs, k=len(docs))
        lines = ["## Account Memory (Retrieved Free-Form Notes)"]
        for nid, _ in ranked:
            lines.append(f"- [{nid}] {self.notes[nid]}")
        text, toks = llm.truncate_to_budget("\n".join(lines))
        return text, toks, {"total_notes": len(self.notes)}

    def snapshot(self) -> dict[str, Any]:
        return {"notes": self.notes, "write_log": self.write_log}


class LooseDocSystem(MemorySystem):
    """Loosely typed single markdown file (/memories/account.md, capped at 2,000 tokens)."""

    name = "loose_doc"

    def __init__(self, account_id: str, ledger: config.SpendLedger | None = None):
        super().__init__(account_id, ledger)
        self.doc = ""

    def ingest_event(self, event: dict) -> None:
        if config.DRY_MODE:
            if not event.get("is_pure_trap"):
                self.doc = (self.doc + f"\n- {event['event_id']}: {event['text'][:140]}").strip()
            self.write_log.append({"event_id": event["event_id"], "is_pure_trap": event.get("is_pure_trap", False), "ops_applied": 0})
            return

        before = self.doc
        resp = llm.create_message(
            step="loose_doc_edit",
            model=config.MEMORY_MODEL,
            messages=[{
                "role": "user",
                "content": (
                    "You maintain a single markdown memory file (/memories/account.md, max ~1,800 tokens) "
                    "for this customer account. Update it cleanly with any durable facts from the new event "
                    "and drop outdated/trivial chatter. Return ONLY the updated markdown file.\n\n"
                    f"CURRENT /memories/account.md:\n{self.doc or '(empty)'}\n\n"
                    f"NEW EVENT ({event['source_channel']} @ {event['date']}):\n{event['text']}"
                ),
            }],
            effort="low",
            max_tokens=2600,
            ledger=self.ledger,
        )
        self.doc, _ = llm.truncate_to_budget(llm.text_of(resp).strip(), budget_tokens=config.MEMORY_TOKEN_BUDGET)
        changed = int(self.doc.strip() != before.strip())
        self.write_log.append({"event_id": event["event_id"], "is_pure_trap": event.get("is_pure_trap", False), "ops_applied": changed, "chars": len(self.doc)})

    def render_memory(self, query: str) -> tuple[str, int, dict[str, Any]]:
        raw = f"## Account Memory (/memories/account.md)\n{self.doc or '(empty)'}"
        text, toks = llm.truncate_to_budget(raw)
        return text, toks, {"chars": len(self.doc)}

    def snapshot(self) -> dict[str, Any]:
        return {"doc": self.doc, "write_log": self.write_log}


class LongContextSystem(MemorySystem):
    name = "long_context"

    def __init__(self, account_id: str, ledger: config.SpendLedger | None = None):
        super().__init__(account_id, ledger)
        self.transcripts: list[str] = []

    def ingest_event(self, event: dict) -> None:
        self.transcripts.append(f"### {event['event_id']} | {event['date']} | {event['source_channel']}\n{event['text']}")

    def render_memory(self, query: str) -> tuple[str, int, dict[str, Any]]:
        raw = "## Full Account History (All Slack Threads & Chorus Transcripts)\n\n" + "\n\n".join(self.transcripts)
        return raw, llm.count_tokens(raw), {"events": len(self.transcripts)}

    def snapshot(self) -> dict[str, Any]:
        return {"events": len(self.transcripts)}


class OracleSystem(MemorySystem):
    name = "oracle"

    def __init__(self, account_id: str, ground_truth_store: dict, ledger: config.SpendLedger | None = None):
        super().__init__(account_id, ledger)
        self.store = SCDStore.model_validate(ground_truth_store)

    def ingest_event(self, event: dict) -> None:
        pass

    def render_memory(self, query: str) -> tuple[str, int, dict[str, Any]]:
        all_slots = [s.name for s in SCHEMA_V1 if self.store.history(s.name)]
        raw = self.store.render_type2_projected(all_slots, self.store.overflow)
        return raw, llm.count_tokens(raw), {"expanded_slots": all_slots}

    def snapshot(self) -> dict[str, Any]:
        return {"store": self.store.model_dump()}


# Order matters: `schema_t2_jev` writes once, then `schema_t1` and `schema_t2_raw` reuse its EXACT store!
ALL_SETUP_NAMES = [
    "schema_t2_jev",
    "schema_t1",
    "schema_t2_raw",
    "loose_notes",
    "loose_doc",
    "long_context",
    "oracle",
]


def make_system(name: str, account: dict, ledger: config.SpendLedger | None = None) -> MemorySystem:
    aid = account["account_id"]
    if name == "schema_t2_jev":
        return SchemaMemorySystem(aid, name=name, mode="t2_jev", ledger=ledger)
    if name == "schema_t1":
        return SchemaMemorySystem(aid, name=name, mode="t1", ledger=ledger)
    if name == "schema_t2_raw":
        return SchemaMemorySystem(aid, name=name, mode="t2_raw", ledger=ledger)
    if name == "loose_notes":
        return LooseNotesSystem(aid, ledger=ledger)
    if name == "loose_doc":
        return LooseDocSystem(aid, ledger=ledger)
    if name == "long_context":
        return LongContextSystem(aid, ledger=ledger)
    if name == "oracle":
        return OracleSystem(aid, account["ground_truth_store"], ledger=ledger)
    raise ValueError(f"Unknown setup: {name}")
