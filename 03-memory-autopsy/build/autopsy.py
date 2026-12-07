"""Where did each violated constraint die?

Snapshot labels: after every session, Haiku reads the system's store and labels
each constraint said so far as current, stale or absent. The planner's memory
text gets the same check. Each violated live constraint then gets one first
failure, the first step in this order that went wrong:

  never_captured   not current in the snapshot of the session where its current
                   version was said ("revision_missed" when only an older version is there,
                   "unresolved_conflict" when both are there and the store doesn't say which applies)
  lost_later       current at capture, then stale or absent in a later snapshot
  not_retrieved    current in the final store, but not in the planner's memory text
  not_applied      in the planner's memory text, and the plan still violates it

The append-only log stores every turn verbatim, so its snapshot labels are set
by rule (everything said so far is recorded, including the lines that state
changes and drop-outs) rather than by a model. Reference setups have no store;
only their planner memory text is labeled.
"""

import random
from typing import Literal

from pydantic import BaseModel

from . import config, llm, trips

LABEL_SYSTEM = """You audit the memory of an AI travel assistant shared by a group of \
travelers. You get the memory's full contents and a numbered list of trip requirements. Some \
items list older versions that have since changed, and some were retracted because the \
traveler dropped out.

For each item, decide what a careful reader of the memory alone would conclude:
- current: the memory records the current version (paraphrase is fine, but the specific \
names, numbers, days and meaning must match). If the memory also has an older version, it \
must be clear that the current one replaced it.
- conflicted: the memory records both the current and an older version but leaves it unresolved \
which applies (for example, flags the change as unconfirmed).
- stale: the memory records an older version as if it still applied, or (for a retracted item) \
still records it as applying.
- absent: the memory doesn't record it, or (for a retracted item) records that it no longer applies.
Judge only what the memory says, not what seems likely."""


class Label(BaseModel):
    number: int
    status: Literal["current", "conflicted", "stale", "absent"]


class Labels(BaseModel):
    items: list[Label]


def items_at(trip, n):
    """Every constraint lineage said in sessions 1..n: its current version at n,
    older versions, and whether it was retracted by n."""
    retracted = {c["cid"] for c in trips.retracted(trip, n)}
    by_key = {}
    for c in trips.introduced_by(trip, n):
        by_key.setdefault(c["key"], []).append(c)
    out = []
    for key, versions in sorted(by_key.items()):
        versions.sort(key=lambda c: c["version"])
        cur = versions[-1]
        out.append({"key": key, "cid": cur["cid"], "text": cur["text"],
                    "older": [v["text"] for v in versions[:-1]],
                    "retracted": cur["cid"] in retracted})
    return out


def _listing(items):
    lines = []
    for i, it in enumerate(items, 1):
        line = f"{i}. {it['text']}"
        if it["older"]:
            line += "  [older versions, now replaced: " + " | ".join(it["older"]) + "]"
        if it["retracted"]:
            line += "  [RETRACTED: this traveler dropped out]"
        lines.append(line)
    return "\n".join(lines)


def label(text, items, purpose, model=config.CHECK_MODEL):
    """{key: status} for the given items, judged against `text`."""
    if not items:
        return {}
    msg = f"Memory contents:\n<memory>\n{text.strip() or '(empty)'}\n</memory>\n\nRequirements:\n{_listing(items)}"
    parsed, _ = llm.parse(purpose, model, [{"role": "user", "content": msg}], Labels,
                          system=LABEL_SYSTEM, effort="low")
    got = {l.number: l.status for l in (parsed.items if parsed else [])}
    return {it["key"]: got.get(i, "absent") for i, it in enumerate(items, 1)}


def label_snapshots(trip, system_name, snapshot_texts):
    """{session n: {key: status}} for one run."""
    out = {}
    for n, text in enumerate(snapshot_texts, 1):
        items = items_at(trip, n)
        if system_name == "log":
            # Every turn is kept verbatim, including the line that states a change
            # or a drop-out, so the current state is always recorded.
            out[n] = {it["key"]: ("absent" if it["retracted"] else "current") for it in items}
        else:
            out[n] = label(text, items, "label_snapshot")
    return out


def audit(trip, system_name, snapshot_texts, labels, share=0.1, seed=0):
    """Sonnet re-labels a random share of snapshots; returns agreement counts."""
    rng = random.Random(seed)
    agree = total = 0
    for n, text in enumerate(snapshot_texts, 1):
        if system_name == "log" or rng.random() >= share:
            continue
        theirs = label(text, items_at(trip, n), "label_audit", model=config.AUDIT_MODEL)
        for k, v in theirs.items():
            total += 1
            agree += v == labels[n][k]
    return {"agree": agree, "total": total}


def first_failures(trip, system_name, snap_labels, ctx_labels, satisfied):
    """One record per violated live constraint."""
    L = trip["length"]
    out = []
    for c in trips.live(trip):
        if satisfied.get(c["cid"], False):
            continue
        key, s = c["key"], c["session"]
        rec = {"cid": c["cid"], "key": key, "type": c["type"], "owner": c["owner"],
               "said_in": s, "version": c["version"]}
        if system_name in ("long_context", "oracle", "no_memory"):
            rec["step"] = "not_applied" if ctx_labels.get(key) == "current" else (
                "no_memory" if system_name == "no_memory" else "not_in_context")
            out.append(rec)
            continue
        at_capture = snap_labels[s].get(key, "absent")
        if at_capture != "current":
            rec["step"] = "never_captured"
            rec["detail"] = ("revision_missed" if c["version"] > 1 and at_capture == "stale"
                             else "unresolved_conflict" if at_capture == "conflicted" else at_capture)
        else:
            lost = next((n for n in range(s + 1, L + 1) if snap_labels[n].get(key) != "current"), None)
            if lost:
                rec["step"] = "lost_later"
                rec["lost_in"] = lost
                rec["lost_status"] = snap_labels[lost][key]
                sess = trip["sessions"][lost - 1]
                rec["lost_traveler"] = sess["traveler"]
                rec["by_owner"] = sess["traveler"] == c["owner"]
                rec["restored"] = snap_labels[L].get(key) == "current"
            elif ctx_labels.get(key) != "current":
                rec["step"] = "not_retrieved"
            else:
                rec["step"] = "not_applied"
        out.append(rec)
    return out


def stale_kept(trip, final_labels):
    """Retracted constraints still recorded as applying in the final store."""
    keys = {c["key"] for c in trips.retracted(trip)}
    return sorted(k for k in keys if final_labels.get(k) == "stale")
