"""The interface every setup implements.

    write(session)      update the store after one session ends (full transcript)
    snapshot()          JSON copy of the store, saved after every session
    snapshot_text()     the store as text, for the snapshot labeler
    context(query)      the memory text the planner gets, within its budget
    events              a log of store edits (session, traveler, op, text) for the autopsy
"""

import copy

from .. import config

BUDGET_CHARS = int(config.PLANNER_MEMORY_TOKENS * config.CHARS_PER_TOKEN)


class MemorySystem:
    name = "base"
    is_reference = False

    def __init__(self, trip):
        self.trip = trip
        self.events = []

    def write(self, sess):
        raise NotImplementedError

    def snapshot(self):
        return copy.deepcopy(self.state())

    def state(self):
        return {}

    def snapshot_text(self):
        return ""

    def context(self, query, budget=BUDGET_CHARS):
        """Memory text for the planner, at most `budget` characters. The run
        lowers `budget` until the text fits the token budget exactly."""
        raise NotImplementedError

    def log(self, sess, op, **kw):
        self.events.append({"session": sess["n"], "traveler": sess["traveler"], "op": op, **kw})


def clip(text, budget=BUDGET_CHARS):
    return text if len(text) <= budget else text[:budget]
