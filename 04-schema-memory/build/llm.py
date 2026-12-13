"""Anthropic SDK wrapper (via `ant auth login`) with cost ledger, spend cap, and $0 dry mode."""

from __future__ import annotations

import threading
from typing import Any, TypeVar

from pydantic import BaseModel

from . import config

T = TypeVar("T", bound=BaseModel)

_client = None
_lock = threading.Lock()


def _get_client():
    global _client
    with _lock:
        if _client is None:
            import anthropic

            _client = anthropic.Anthropic(max_retries=6)
    return _client


def count_tokens(text: str, model: str = config.ANSWER_MODEL) -> int:
    if not text:
        return 0
    if config.DRY_MODE:
        return max(1, int(len(text) / config.CHARS_PER_TOKEN))
    r = _get_client().messages.count_tokens(
        model=model,
        messages=[{"role": "user", "content": text}],
    )
    return int(r.input_tokens)


def truncate_to_budget(text: str, budget_tokens: int = config.MEMORY_TOKEN_BUDGET) -> tuple[str, int]:
    """Ensure memory text fits within budget_tokens without overflowing."""
    if not text:
        return "", 0
    toks = count_tokens(text)
    if toks <= budget_tokens:
        return text, toks
    # Binary search on line prefix to stay cleanly under budget
    lines = text.splitlines()
    lo, hi = 0, len(lines)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        cand = "\n".join(lines[:mid]) + "\n... [truncated to memory budget]"
        if count_tokens(cand) <= budget_tokens:
            lo = mid
        else:
            hi = mid - 1
    out = "\n".join(lines[:lo]) + "\n... [truncated to memory budget]"
    return out, count_tokens(out)


def _record_usage(step: str, model: str, resp: Any, ledger: config.SpendLedger | None) -> None:
    if not ledger or not hasattr(resp, "usage"):
        return
    u = resp.usage
    ledger.record(
        step=step,
        model=model,
        input_tokens=getattr(u, "input_tokens", 0) or 0,
        output_tokens=getattr(u, "output_tokens", 0) or 0,
        cache_read=getattr(u, "cache_read_input_tokens", 0) or 0,
        cache_write=getattr(u, "cache_creation_input_tokens", 0) or 0,
    )


def create_message(
    *,
    step: str,
    model: str,
    messages: list[dict[str, Any]],
    system: str | None = None,
    tools: list[dict[str, Any]] | None = None,
    effort: str = "low",
    max_tokens: int = 4096,
    ledger: config.SpendLedger | None = None,
) -> Any:
    est_in = sum(len(str(m.get("content", ""))) for m in messages) // 3 + (len(system or "") // 3)
    if ledger:
        ledger.check_before_call(model, est_in, min(max_tokens, 800))
    kw: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": messages,
        "thinking": {"type": "adaptive", "display": "summarized"},
        "output_config": {"effort": effort},
    }
    if system is not None:
        kw["system"] = system
    if tools:
        kw["tools"] = tools
    resp = _get_client().messages.create(**kw)
    _record_usage(step, model, resp, ledger)
    return resp


def parse_structured(
    *,
    step: str,
    model: str,
    messages: list[dict[str, Any]],
    schema: type[T],
    system: str | None = None,
    effort: str = "low",
    max_tokens: int = 4096,
    ledger: config.SpendLedger | None = None,
) -> T:
    est_in = sum(len(str(m.get("content", ""))) for m in messages) // 3 + (len(system or "") // 3)
    if ledger:
        ledger.check_before_call(model, est_in, min(max_tokens, 800))
    kw: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": messages,
        "thinking": {"type": "adaptive", "display": "summarized"},
        "output_config": {"effort": effort},
        "output_format": schema,
    }
    if system is not None:
        kw["system"] = system
    resp = _get_client().messages.parse(**kw)
    _record_usage(step, model, resp, ledger)
    if resp.parsed_output is None:
        raise RuntimeError(f"Structured parse returned None for step={step}")
    return resp.parsed_output


def text_of(resp: Any) -> str:
    return "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")


def tool_calls_of(resp: Any) -> list[dict[str, Any]]:
    out = []
    for b in resp.content:
        if getattr(b, "type", None) == "tool_use":
            out.append({"id": b.id, "name": b.name, "input": b.input})
    return out
