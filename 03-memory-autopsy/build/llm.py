"""One place for every model call: client, cost ledger, spending cap, token counts.

Every call is logged to the active ledger with its purpose, so a run's cost can
be broken down by step. A run stops before any call once its cap is reached.
"""

import json
import threading
from dataclasses import dataclass, field

from . import config

_client = None
_lock = threading.Lock()


class SpendingCapReached(RuntimeError):
    pass


@dataclass
class Ledger:
    cap_dollars: float = 1.5
    rows: list = field(default_factory=list)

    def dollars(self):
        return sum(r["dollars"] for r in self.rows)

    def by_purpose(self):
        out = {}
        for r in self.rows:
            p = out.setdefault(r["purpose"], {"calls": 0, "dollars": 0.0, "input": 0, "output": 0})
            p["calls"] += 1
            p["dollars"] += r["dollars"]
            p["input"] += r["input_tokens"]
            p["output"] += r["output_tokens"]
        return out


LEDGER = Ledger()


def client():
    global _client
    if _client is None:
        if config.DRY:
            from .fake import FakeClient
            _client = FakeClient()
        else:
            import anthropic
            _client = anthropic.Anthropic(max_retries=6)
    return _client


def _cost(model, usage):
    p_in, p_out = config.PRICES[model]
    cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
    cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
    return (usage.input_tokens * p_in + cache_read * p_in * 0.1 + cache_write * p_in * 1.25
            + usage.output_tokens * p_out) / 1e6


def _record(purpose, model, r):
    u = r.usage
    row = {"purpose": purpose, "model": model, "input_tokens": u.input_tokens,
           "output_tokens": u.output_tokens,
           "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
           "dollars": _cost(model, u), "stop_reason": r.stop_reason}
    with _lock:
        LEDGER.rows.append(row)
    if r.stop_reason in ("refusal", "max_tokens"):
        print(f"  warning: {purpose} stopped with {r.stop_reason}")
    return row


def _check_cap():
    if LEDGER.dollars() >= LEDGER.cap_dollars:
        raise SpendingCapReached(f"spent ${LEDGER.dollars():.3f}, cap ${LEDGER.cap_dollars:.2f}")


def _common(model, effort, max_tokens, system, messages):
    kw = dict(model=model, max_tokens=max_tokens, messages=messages,
              thinking={"type": "adaptive", "display": "summarized"},
              output_config={"effort": effort})
    if system is not None:
        kw["system"] = system
    return kw


def create(purpose, model, messages, system=None, tools=None, effort="low", max_tokens=8000):
    _check_cap()
    kw = _common(model, effort, max_tokens, system, messages)
    if tools:
        kw["tools"] = tools
    r = client().messages.create(**kw)
    _record(purpose, model, r)
    return r


def parse(purpose, model, messages, schema, system=None, effort="low", max_tokens=8000):
    """Structured output: returns (parsed pydantic object or None, raw response)."""
    _check_cap()
    kw = _common(model, effort, max_tokens, system, messages)
    r = client().messages.parse(output_format=schema, **kw)
    _record(purpose, model, r)
    return r.parsed_output, r


def count_tokens(text, model=config.PLANNER_MODEL):
    """Exact token count of `text` as one user message (free endpoint)."""
    if config.DRY:
        return len(text) // config.CHARS_PER_TOKEN
    r = client().messages.count_tokens(model=model, messages=[{"role": "user", "content": text or "-"}])
    return r.input_tokens


def text_of(r):
    return "".join(b.text for b in r.content if b.type == "text")


def thinking_of(r):
    return "\n".join(getattr(b, "thinking", "") or "" for b in r.content if b.type == "thinking")


def dump_ledger(path):
    path.write_text(json.dumps({"dollars": LEDGER.dollars(), "by_purpose": LEDGER.by_purpose(),
                                "rows": LEDGER.rows}, indent=1))
