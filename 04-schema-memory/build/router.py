"""Calibrated Jev router for write-side slot gating and 1-call Single-vs-Chain read gating."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass

import httpx

from . import config
from .schema import OVERFLOW_GATE_PROMPT, SCHEMA_V1, SlotSpec


@dataclass
class RouteResult:
    scores: dict[str, float]
    overflow_score: float | None
    model: str
    input_tokens: int
    global_chain_score: float | None = None


def _jev_post(payload: dict, attempts: int = 6) -> dict:
    key = config.get_jev_api_key()
    headers = {"Authorization": f"Bearer {key}"}
    for attempt in range(attempts):
        resp = httpx.post(config.JEV_URL, timeout=120, headers=headers, json=payload)
        if resp.status_code != 429 and resp.status_code < 500:
            resp.raise_for_status()
            return resp.json()
        time.sleep(min(30, 2**attempt) + random.random())
    resp.raise_for_status()
    return {}


def _dry_score_text(text: str, spec: SlotSpec) -> float:
    low = text.lower()
    keywords = {
        "champion_and_power_map": ["champion", "blocker", "sponsor", "reorg", "cold"],
        "competitive_landscape": ["competitor", "snowflake", "databricks", "make.com", "rival"],
        "unspoken_objections": ["ciso", "objection", "audit", "residency", "saml", "soc2", "pii", "baa", "relapse"],
        "deal_strategy_graveyard": ["pitch", "poc", "play", "abandoned", "ruled out", "pb_", "sandbox", "pilot"],
        "commercial_and_budget_posture": ["budget", "freeze", "cfo", "spend", "cap", "expansion", "starter", "multi-year"],
        "real_timeline_and_slippage": ["deadline", "slipped", "commit", "close date", "credible", "cutover"],
        "comms_guardrails_and_red_lines": ["do not email", "don't email", "sign-off", "guardrail"],
        "temporary_conditions": ["code freeze", "freeze", "temporary", "blackout"],
        "account_risk_and_sentiment_arc": ["qbr", "tone", "agenda", "sentiment", "frustrated", "delighted", "neutral", "risk"],
        "team_alignment_and_autonomy": ["send", "email", "recap", "autonomy", "tug-of-war", "disagree", "confirm"],
        "open_commitments_and_blockers": ["promised", "deliverable", "stalled"],
    }
    hits = sum(1 for kw in keywords.get(spec.name, []) if kw in low)
    if hits >= 2:
        return 0.86
    if hits == 1:
        return 0.60
    return 0.05


def route_write_event(
    *,
    event_text: str,
    source_channel: str,
    include_overflow: bool = True,
    backend: str = "jev",
    ledger: config.SpendLedger | None = None,
) -> RouteResult:
    """Score which of the 11 fixed slots (and optional overflow) an incoming Slack/Chorus event touches."""
    if config.DRY_MODE or backend == "dry":
        scores = {s.name: _dry_score_text(event_text, s) for s in SCHEMA_V1}
        ov = 0.85 if "OUT-OF-SCHEMA NUGGET" in event_text else 0.06
        return RouteResult(scores=scores, overflow_score=ov if include_overflow else None, model="dry-router", input_tokens=0)

    questions = {s.name: {"type": "noul", "instructions": s.write_gate_prompt} for s in SCHEMA_V1}
    if include_overflow:
        questions["__overflow__"] = {"type": "noul", "instructions": OVERFLOW_GATE_PROMPT}

    est_tokens = max(200, len(event_text) // 3 + len(questions) * 45)
    if ledger:
        ledger.check_before_call(config.JEV_MODEL, est_tokens)
    data = _jev_post(
        {
            "model": config.JEV_MODEL,
            "state": {"source_channel": source_channel, "conversation": event_text},
            "questions": questions,
        }
    )
    answers = data["answers"]
    in_tok = data.get("usage", {}).get("input_tokens", est_tokens)
    if ledger:
        ledger.record("write_route", config.JEV_MODEL, in_tok)
    scores = {s.name: float(answers[s.name]["noul"]) for s in SCHEMA_V1}
    ov_score = float(answers["__overflow__"]["noul"]) if include_overflow else None
    return RouteResult(
        scores=scores,
        overflow_score=ov_score,
        model=data.get("model", config.JEV_MODEL),
        input_tokens=in_tok,
    )


def route_single_vs_chain(
    *,
    user_query: str,
    current_card: dict[str, str],
    slots_with_chains: list[SlotSpec],
    backend: str = "jev",
    ledger: config.SpendLedger | None = None,
) -> RouteResult:
    """1-call Jev Global Single-vs-Chain Gate + per-slot chain ranker."""
    if not slots_with_chains:
        return RouteResult(scores={}, overflow_score=None, model=backend, input_tokens=0, global_chain_score=0.0)

    if config.DRY_MODE or backend == "dry":
        low = user_query.lower()
        is_singular = any(k in low for k in ["quick sanity check", "currently running", "still active right now", "personal preferences"])
        scores = {s.name: _dry_score_text(user_query, s) for s in slots_with_chains}
        return RouteResult(
            scores=scores,
            overflow_score=None,
            model="dry-router",
            input_tokens=0,
            global_chain_score=0.18 if is_singular else 0.85,
        )

    questions: dict[str, dict[str, str]] = {
        "__global_need_chain__": {
            "type": "noul",
            "instructions": (
                "The assistant ALREADY sees the current values in `current_memory_card`. "
                "To answer `user_message` accurately and safely, does the assistant need the HISTORICAL CHAIN "
                "of prior versions (e.g., whether a budget or sentiment is trending up vs. down, whether an "
                "objection resurfaced after being resolved, why a prior playbook failed, whether dates slipped "
                "repeatedly, whether Slack and Chorus conflicted, or—when taking an external action like sending "
                "an email—whether team autonomy has been oscillating/contested)? "
                "Answer NO if the current value alone completely answers a simple current-state lookup."
            ),
        }
    }
    for s in slots_with_chains:
        cur_val = current_card.get(s.name, "(see card)")
        questions[s.name] = {
            "type": "noul",
            "instructions": (
                f"Current memory for '{s.name}': {cur_val}. "
                f"Would pulling the PRIOR HISTORICAL VERSIONS (full change trail) of '{s.name}' materially "
                f"change or improve the reply to `user_message`? "
                f"Answer NO if the current value alone is enough or if '{s.name}' is unrelated."
            ),
        }

    state = {"user_message": user_query, "current_memory_card": current_card}
    est_tokens = max(250, (len(user_query) + len(str(current_card))) // 3 + len(questions) * 50)
    if ledger:
        ledger.check_before_call(config.JEV_MODEL, est_tokens)
    data = _jev_post({"model": config.JEV_MODEL, "state": state, "questions": questions})
    answers = data["answers"]
    in_tok = data.get("usage", {}).get("input_tokens", est_tokens)
    if ledger:
        ledger.record("read_route", config.JEV_MODEL, in_tok)

    g_score = float(answers["__global_need_chain__"]["noul"])
    scores = {s.name: float(answers[s.name]["noul"]) for s in slots_with_chains}
    return RouteResult(
        scores=scores,
        overflow_score=None,
        model=data.get("model", config.JEV_MODEL),
        input_tokens=in_tok,
        global_chain_score=g_score,
    )
