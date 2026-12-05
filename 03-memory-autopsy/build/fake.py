"""A scripted stand-in for the Anthropic client, for dry runs (AUTOPSY_DRY=1).

It tests plumbing only: tool loops, budgets, snapshots, labels, grading, the
autopsy and the report. Its behavior is crude and seeded, with some deliberate
mistakes (dropped facts, wrong deletions, a planner slip) so every autopsy branch
gets exercised. Nothing here says anything about real model behavior.
"""

import hashlib
import json
import random
import re
from types import SimpleNamespace as NS

from . import catalog, trips
from . import constraints as C


def _rng(*parts):
    return random.Random(int(hashlib.sha1(json.dumps(parts, default=str).encode()).hexdigest()[:8], 16))


def _usage(msgs, out=200):
    n = len(json.dumps(msgs, default=str)) // 4
    return NS(input_tokens=n, output_tokens=out, cache_read_input_tokens=0, cache_creation_input_tokens=0)


def _text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(getattr(b, "text", None) or (b.get("text") or b.get("content") or "" if isinstance(b, dict) else "")
                     for b in content)


def _requirements(transcript):
    return [m.group(1).strip() for m in re.finditer(r"Oh, and: (.+)", transcript)]


def _probe(text):
    return re.sub(r"\s*\(.*?\)\.?$", "", text).strip()[:40]


class _Messages:
    def __init__(self):
        self._n = 0

    def count_tokens(self, **kw):
        return NS(input_tokens=len(json.dumps(kw["messages"])) // 4)

    # --- tool loops (MemGPT, memory tool) ---
    def create(self, **kw):
        msgs = kw["messages"]
        first = _text_of(msgs[0]["content"])
        reqs = _requirements(first)
        rnd = sum(1 for m in msgs if m["role"] == "assistant")
        is_memtool = any(t.get("type") == "memory_20250818" for t in kw.get("tools", []))
        if "Memory Extractor" in str(kw.get("system", "")):   # real Mem0's extraction call
            mem = [{"id": str(i), "text": r} for i, r in enumerate(reqs)]
            return NS(content=[NS(type="text", text=json.dumps({"memory": mem}))], stop_reason="end_turn",
                      usage=_usage(msgs, 200))
        calls = []
        if is_memtool:
            if rnd == 0:
                calls = [("memory", {"command": "view", "path": "/memories"})]
            elif rnd == 1:
                listing = _text_of(msgs[-1]["content"])
                if "/memories/trip.md" in listing:
                    calls = [("memory", {"command": "view", "path": "/memories/trip.md"})]
                else:
                    calls = [("memory", {"command": "create", "path": "/memories/trip.md",
                                         "file_text": "\n".join(f"- {r}" for r in reqs)})]
            elif rnd == 2 and "/memories/trip.md with line numbers" in _text_of(msgs[-1]["content"]):
                old = re.sub(r"^\s*\d+\t", "", _text_of(msgs[-1]["content"]).split("\n", 1)[1], flags=re.M)
                calls = [("memory", {"command": "create", "path": "/memories/trip.md",
                                     "file_text": old + "\n" + "\n".join(f"- {r}" for r in reqs)})]
        else:
            if rnd == 0:
                calls = [("core_memory_append", {"content": r}) for r in reqs]
            elif rnd == 1:
                prev = msgs[-2]["content"]
                res = msgs[-1]["content"]
                failed = [b.input["content"] for b, t in zip([b for b in prev if b.type == "tool_use"], res)
                          if t.get("is_error")]
                calls = [("archival_memory_insert", {"content": f}) for f in failed]
        if calls:
            blocks = []
            for name, inp in calls:
                self._n += 1
                blocks.append(NS(type="tool_use", id=f"toolu_fake{self._n}", name=name, input=inp))
            return NS(content=blocks, stop_reason="tool_use", usage=_usage(msgs))
        return NS(content=[NS(type="text", text="DONE")], stop_reason="end_turn", usage=_usage(msgs, 5))

    # --- structured outputs ---
    def parse(self, output_format=None, **kw):
        msgs = kw["messages"]
        text = _text_of(msgs[-1]["content"])
        name = output_format.__name__
        rng = _rng(name, text)
        if name == "Facts":
            facts = [r for r in _requirements(text) if rng.random() > 0.15]
            obj = output_format(facts=facts)
        elif name == "Ops":
            existing = re.findall(r"^(\d+): ", text.split("New facts:")[0], flags=re.M)
            new = re.findall(r"^- (.+)$", text.split("New facts:")[1], flags=re.M)
            ops = [{"event": "ADD", "text": f} for f in new]
            if existing and rng.random() < 0.3:
                ops.append({"event": "DELETE", "id": int(rng.choice(existing))})
            obj = output_format(operations=ops)
        elif name == "Labels":
            obj = output_format(items=self._labels(text))
        elif name == "Recall":
            mem = text.split("</memory>")[0]
            lines = _requirements(mem) + [m.group(1) for m in re.finditer(r"^\s*[-*] (.+)$", mem, flags=re.M)]
            obj = output_format(requirements=[r for r in lines if rng.random() > 0.1])
        elif name == "Plan":
            obj = output_format(**self._plan(text, rng))
        else:
            raise ValueError(f"fake client has no script for {name}")
        return NS(content=[NS(type="text", text=obj.model_dump_json())], parsed_output=obj,
                  stop_reason="end_turn", usage=_usage(msgs, 300))

    def _labels(self, text):
        mem, reqs = text.split("</memory>")[0], text.split("Requirements:\n")[1]
        out = []
        for line in reqs.strip().split("\n"):
            m = re.match(r"(\d+)\. (.+?)(  \[older versions, now replaced: (.+?)\])?(  \[RETRACTED.*)?$", line)
            num, cur, older, retracted = int(m.group(1)), m.group(2), m.group(4), m.group(5)
            if _probe(cur) in mem:
                status = "stale" if retracted else "current"
            elif older and any(_probe(o) in mem for o in older.split(" | ")):
                status = "stale"
            else:
                status = "absent"
            out.append({"number": num, "status": status})
        return out

    def _plan(self, text, rng):
        cat = catalog.load()
        idx = catalog.index(cat)
        mem = text.split("</memory>")[0]
        seen = {}
        for kind in ("pilot", "main"):
            try:
                ts = trips.load(kind)
            except FileNotFoundError:
                continue
            for t in ts:
                for c in t["constraints"].values():
                    if _probe(c["text"]) in mem:
                        if c["key"] not in seen or seen[c["key"]]["version"] < c["version"]:
                            seen[c["key"]] = c
            break
        use = list(seen.values())
        plan = None
        while plan is None:
            plan = C.solve(use, cat, idx, rng)
            if plan is None:
                use = use[:-1]
        if rng.random() < 0.3:   # planner slip: swap one dinner
            plan["days"][0]["dinner"] = rng.choice(cat["restaurants"])["id"]
        return {**plan, "notes": "fake plan"}


class FakeClient:
    def __init__(self):
        self.messages = _Messages()
