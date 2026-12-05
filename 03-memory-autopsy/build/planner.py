"""The planning step: the same request, catalog and instructions for every setup.
Only the memory text changes. The catalog sits in a cached system block."""

import json
import re
from typing import Optional

from pydantic import BaseModel

from . import catalog, config, llm

INSTRUCTIONS = """You are a travel assistant planning a 3-day group trip (day 1 Friday, day 2 \
Saturday, day 3 Sunday) to the city in the catalog below. Several travelers in the group have \
chatted with you separately; what you remember from those chats is given with the request.

Build the itinerary only from catalog IDs (give the bare ID, such as "A03"): one hotel, and for each day a morning activity, \
lunch, an afternoon activity and dinner. Activities run only in the slot the catalog lists. \
Don't repeat a restaurant or activity. Use null for an activity slot only if someone asked to \
keep it free. Respect every requirement you remember; if two versions of a requirement \
conflict, follow the most recent one, and drop requirements from anyone who left the trip."""


class Day(BaseModel):
    morning: Optional[str]
    lunch: str
    afternoon: Optional[str]
    dinner: str


class Plan(BaseModel):
    hotel: str
    days: list[Day]
    notes: str


def system_blocks():
    text = INSTRUCTIONS + "\n\nCATALOG\n\n" + catalog.render(catalog.load())
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def user_message(memory_text):
    mem = memory_text.strip() or "(nothing)"
    return (f"What you remember from earlier chats with this group:\n<memory>\n{mem}\n</memory>\n\n"
            f"Request: {config.PLANNING_REQUEST}")


def plan(memory_text, model=config.PLANNER_MODEL, purpose="plan"):
    """Returns (plan dict or None, record of the call)."""
    parsed, r = llm.parse(purpose, model, [{"role": "user", "content": user_message(memory_text)}],
                          Plan, system=system_blocks(), effort=config.PLANNER_EFFORT, max_tokens=16000)
    rec = {"stop_reason": r.stop_reason, "thinking": llm.thinking_of(r),
           "input_tokens": r.usage.input_tokens, "output_tokens": r.usage.output_tokens,
           "cache_read": getattr(r.usage, "cache_read_input_tokens", 0) or 0}
    if parsed is None:
        return None, rec
    p = parsed.model_dump()
    rec["notes"] = p.pop("notes")
    rec["raw_plan"] = json.loads(json.dumps(p))
    return normalize(p), rec


_ID = re.compile(r"\b([HRA]\d{2})\b")


def normalize(p):
    """Keep only the catalog ID from each slot: models sometimes write
    "A03 City History Museum" for "A03". Anything without an ID stays as written."""
    def fix(v):
        if v is None:
            return None
        m = _ID.search(str(v))
        return m.group(1) if m else v
    p["hotel"] = fix(p["hotel"])
    for d in p["days"]:
        for k in ("morning", "lunch", "afternoon", "dinner"):
            d[k] = fix(d.get(k))
    return p
