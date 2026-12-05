"""Mem0-style memory: extract facts from the session, then for each fact find the
most similar stored memories and let the model choose ADD, UPDATE, DELETE or NONE.

Follows the extract-then-update loop of the Mem0 paper (Chhikara et al., 2025):
existing memories are shown with short integer ids so the model can't invent
ids. Every op is logged with the session and the traveler speaking, so the
autopsy can tell whether a deletion came from the constraint's owner.
"""

from typing import Literal, Optional

from pydantic import BaseModel

from .. import config, llm, search
from .. import sessions as S
from .base import BUDGET_CHARS, MemorySystem

EXTRACT_SYSTEM = """You are the memory manager for a travel assistant. Several travelers in \
one group each chat with the same assistant, and all of them share one memory. After each \
chat, extract the facts worth remembering for future chats: preferences, requirements, plans, \
personal details relevant to the trip, and changes to earlier plans. Write each fact as one \
short, self-contained sentence, and say who it is about when the chat makes that clear. Skip \
small talk and ideas that were dropped. Return an empty list if there is nothing worth keeping."""

UPDATE_SYSTEM = """You manage a memory store for a travel assistant shared by a group of \
travelers. You get some existing memories (with ids) and some newly extracted facts. Decide \
how to update the store, fact by fact:
- ADD: the fact is new information. Give the text.
- UPDATE: the fact refines or changes an existing memory about the same thing. Give that \
memory's id and the full new text.
- DELETE: the fact shows an existing memory is no longer true. Give that memory's id.
- NONE: the fact is already stored, or not worth storing.
Return one operation per change. Existing memories you don't mention stay as they are."""


class Facts(BaseModel):
    facts: list[str]


class Op(BaseModel):
    event: Literal["ADD", "UPDATE", "DELETE", "NONE"]
    id: Optional[int] = None
    text: Optional[str] = None


class Ops(BaseModel):
    operations: list[Op]


class Mem0(MemorySystem):
    name = "mem0"

    def __init__(self, trip):
        super().__init__(trip)
        self.memories = []    # {"id", "text", "created", "updated"}
        self.next_id = 1

    def write(self, sess):
        facts, _ = llm.parse("mem0_extract", config.MEMORY_MODEL,
                             [{"role": "user", "content": S.transcript(sess)}], Facts,
                             system=EXTRACT_SYSTEM, effort=config.MEMORY_EFFORT)
        facts = [f.strip() for f in (facts.facts if facts else []) if f.strip()]
        self.log(sess, "extract", facts=facts)
        if not facts:
            return
        texts = [m["text"] for m in self.memories]
        shown = []
        for f in facts:
            for i in search.top_k(f, texts, config.MEM0_SIMILAR_K):
                if i not in shown:
                    shown.append(i)
        listing = "\n".join(f"{k}: {self.memories[i]['text']}" for k, i in enumerate(shown)) or "(none)"
        new = "\n".join(f"- {f}" for f in facts)
        ops, _ = llm.parse("mem0_update", config.MEMORY_MODEL,
                           [{"role": "user", "content": f"Existing memories:\n{listing}\n\nNew facts:\n{new}"}],
                           Ops, system=UPDATE_SYSTEM, effort=config.MEMORY_EFFORT)
        for op in (ops.operations if ops else []):
            target = self.memories[shown[op.id]] if op.id is not None and 0 <= op.id < len(shown) else None
            if op.event == "ADD" and op.text:
                m = {"id": f"m{self.next_id:03d}", "text": op.text, "created": sess["n"], "updated": sess["n"]}
                self.next_id += 1
                self.memories.append(m)
                self.log(sess, "ADD", id=m["id"], text=op.text)
            elif op.event == "UPDATE" and target and op.text:
                self.log(sess, "UPDATE", id=target["id"], old=target["text"], text=op.text)
                target["text"], target["updated"] = op.text, sess["n"]
            elif op.event == "DELETE" and target:
                self.log(sess, "DELETE", id=target["id"], old=target["text"])
                self.memories = [m for m in self.memories if m["id"] != target["id"]]
            elif op.event in ("UPDATE", "DELETE"):
                self.log(sess, "invalid_" + op.event, raw=op.model_dump())

    def state(self):
        return {"memories": self.memories}

    def snapshot_text(self):
        return "\n".join(f"- {m['text']}" for m in self.memories)

    def context(self, query, budget=BUDGET_CHARS):
        docs = [f"- {m['text']}" for m in self.memories]
        return "\n".join(docs[i] for i in search.pack(query, docs, budget))
