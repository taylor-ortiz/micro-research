"""Append-only log: every turn is stored verbatim with its speaker. No model call
at write time. The planner gets the turns that shared search ranks highest for
the planning request, up to the budget, in chronological order."""

from .. import search
from .base import BUDGET_CHARS, MemorySystem


class Log(MemorySystem):
    name = "log"

    def __init__(self, trip):
        super().__init__(trip)
        self.entries = []

    def write(self, sess):
        for t in sess["turns"]:
            who = sess["traveler"] if t["speaker"] == "traveler" else "Assistant"
            self.entries.append({"id": f"e{len(self.entries) + 1:04d}", "session": sess["n"],
                                 "text": f"[session {sess['n']}] {who}: {t['text']}"})
        self.log(sess, "append", count=len(sess["turns"]))

    def state(self):
        return {"entries": self.entries}

    def snapshot_text(self):
        return "\n".join(e["text"] for e in self.entries)

    def context(self, query, budget=BUDGET_CHARS):
        docs = [e["text"] for e in self.entries]
        return "\n".join(docs[i] for i in search.pack(query, docs, budget))
