"""Reference setups: long context (every transcript, no budget), oracle (the true
live constraint list) and no memory."""

from .. import sessions as S
from .. import trips
from .base import MemorySystem


class LongContext(MemorySystem):
    name = "long_context"
    is_reference = True

    def __init__(self, trip):
        super().__init__(trip)
        self.chats = []

    def write(self, sess):
        self.chats.append(S.transcript(sess))

    def state(self):
        return {"sessions": len(self.chats)}

    def snapshot_text(self):
        return "\n\n".join(self.chats)

    def context(self, query, budget=None):
        return "\n\n".join(self.chats)


class Oracle(MemorySystem):
    name = "oracle"
    is_reference = True

    def write(self, sess):
        pass

    def context(self, query, budget=None):
        return "Current trip requirements:\n" + "\n".join(f"- {c['text']}" for c in trips.live(self.trip))


class NoMemory(MemorySystem):
    name = "no_memory"
    is_reference = True

    def write(self, sess):
        pass

    def context(self, query, budget=None):
        return ""
