"""Per-chat recall check: before each new chat (i.e. after session n's memory write),
the assistant answers RECALL_QUESTION from its current memory only, and the answer is
labelled against the true requirements at that point. This gives each recall failure
a chat number; the snapshot labels then say why (never saved, lost, or stored but not found).

Run inside build.run (run_one), so it is part of every main-run result as "recall"."""

from pydantic import BaseModel

from . import autopsy, config, llm

RECALL_SYSTEM = """You are a travel assistant helping a group plan a 3-day trip. You only know \
what is in your memory below. Answer the question using only that memory. List each \
requirement on its own line with who asked for it. If the memory shows a requirement was \
changed, give only the current version; leave out anything from someone who left the trip. \
Do not guess or add anything that isn't in memory. If memory is empty, return an empty list."""


class Recall(BaseModel):
    requirements: list[str]


def ask(memory_text):
    if not memory_text.strip():
        return []
    msg = f"Memory:\n<memory>\n{memory_text.strip()}\n</memory>\n\n{config.RECALL_QUESTION}"
    parsed, _ = llm.parse("recall_answer", config.MEMORY_MODEL, [{"role": "user", "content": msg}],
                          Recall, system=RECALL_SYSTEM, effort="low")
    return parsed.requirements if parsed else []


def check(trip, sysm, n, budget_chars):
    """Recall at the point just after session n. Returns {"n", "answer", "labels"}."""
    items = autopsy.items_at(trip, n)
    if sysm.name == "oracle":
        labels = {it["key"]: ("absent" if it["retracted"] else "current") for it in items}
        return {"n": n, "answer": None, "labels": labels, "correct": _correct(items, labels)}
    text = sysm.context(config.RECALL_QUESTION, None if sysm.name == "long_context" else budget_chars)
    answer = ask(text)
    labels = autopsy.label("\n".join(f"- {a}" for a in answer), items, "recall_grade") if answer else \
        {it["key"]: "absent" for it in items}
    return {"n": n, "answer": answer, "labels": labels, "correct": _correct(items, labels)}


def _correct(items, labels):
    """Per requirement: recalled as it stands now (retracted ones: not recalled as applying)."""
    return {it["key"]: (labels.get(it["key"]) != "stale") if it["retracted"] else (labels.get(it["key"]) == "current")
            for it in items}


def failures(trip, setup, recall, snap_labels):
    """For each requirement lineage: the first point after it was said where recall
    is not 'current' (retracted ones: where it is still recalled as applying).
    cause comes from the snapshot at that point."""
    out = []
    by_n = {r["n"]: r["labels"] for r in recall}
    L = max(by_n)   # last chat with a recall check
    for it in autopsy.items_at(trip, L):
        key = it["key"]
        said = min(n for n in by_n if key in by_n[n])
        for n in range(said, L + 1):
            items_n = {x["key"]: x for x in autopsy.items_at(trip, n)}
            want_absent = items_n[key]["retracted"]
            got = by_n[n].get(key, "absent")
            bad = (got == "stale") if want_absent else (got != "current")
            if not bad:
                continue
            snap = snap_labels.get(n, {}).get(key) if snap_labels else None
            if setup in ("long_context", "no_memory", "oracle"):
                cause = "no_memory" if setup == "no_memory" else "not_recalled"
            elif want_absent:
                cause = "stale_in_memory" if snap == "stale" else "stale_recalled_anyway"
            elif snap != "current":
                cause = "not_in_memory"   # never saved, overwritten or deleted by this point
            else:
                cause = "stored_not_recalled"   # in memory but search/answer missed it
            out.append({"key": key, "cid": items_n[key]["cid"], "said_in": said, "failed_at": n,
                        "recall_status": got, "snapshot_status": snap, "cause": cause,
                        "retracted": want_absent})
            break
    return out
