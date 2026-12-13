"""Configuration, paths, pricing, and spend-cap ledger for Study 04 (Main Run).

Claude credentials come from `ant auth login` (or ANTHROPIC_API_KEY).
Jev credentials come from JEV_API_KEY in `.env` or environment.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DRY_MODE = os.environ.get("SCHEMA_DRY", "0") == "1"
OUT = DATA / "dry" if DRY_MODE else DATA

load_dotenv(ROOT / ".env")

JEV_URL = "https://api.typesafe.ai/v1/systemone"
JEV_MODEL = "jev-latest"

# Study 03 model split: Haiku 5.5 for events & memory writes, Sonnet 5.5 for answering & blind critic
MEMORY_MODEL = "claude-haiku-5-5"
ANSWER_MODEL = "claude-sonnet-5-5"
CRITIC_MODEL = "claude-sonnet-5-5"

MEMORY_EFFORT = "low"
ANSWER_EFFORT = "medium"

# Memory prompt budget (excluding deterministic CRM System-of-Record block)
MEMORY_TOKEN_BUDGET = 2000
CHARS_PER_TOKEN = 3.2

# Pricing in USD per 1M tokens (input, output)
PRICES: dict[str, tuple[float, float]] = {
    "jev-latest": (0.042, 0.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}

# Pilot-calibrated Jev thresholds (frozen before main run!)
JEV_WRITE_CUTOFF = 0.55        # pilot: real ev_01 forecasts 0.40-0.79, pure traps <= 0.06
JEV_OVERFLOW_CUTOFF = 0.70     # pilot: overflow nuggets ~0.90, traps <= 0.07
JEV_GLOBAL_CHAIN_CUTOFF = 0.48 # calibrated on 12-scenario test: single 0.17-0.25, chain 0.52-0.90
JEV_READ_SLOT_CUTOFF = 0.40
JEV_READ_TOP_K = 3


def get_jev_api_key() -> str:
    key = os.environ.get("JEV_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "JEV_API_KEY is not set. Add it to 04-schema-memory/.env or export it."
        )
    return key


def estimate_cost(
    model: str,
    input_tokens: int,
    output_tokens: int = 0,
    cache_read: int = 0,
    cache_write: int = 0,
) -> float:
    in_p, out_p = PRICES.get(model, (0.0, 0.0))
    return (
        input_tokens * in_p
        + cache_read * in_p * 0.10
        + cache_write * in_p * 1.25
        + output_tokens * out_p
    ) / 1_000_000.0


class BudgetExceededError(RuntimeError):
    """Raised before an API call when the run would exceed --max-dollars."""


@dataclass
class SpendLedger:
    max_dollars: float = 12.0
    log_path: Path | None = None
    total_dollars: float = 0.0
    total_calls: int = 0
    by_step: dict[str, dict[str, float | int]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def check_before_call(self, model: str, est_input_tokens: int, est_output_tokens: int = 0) -> None:
        est = estimate_cost(model, est_input_tokens, est_output_tokens)
        with self._lock:
            if self.total_dollars + est > self.max_dollars:
                raise BudgetExceededError(
                    f"Spend cap reached: current=${self.total_dollars:.4f} + est=${est:.4f} "
                    f"> cap=${self.max_dollars:.2f}"
                )

    def record(
        self,
        step: str,
        model: str,
        input_tokens: int,
        output_tokens: int = 0,
        cache_read: int = 0,
        cache_write: int = 0,
    ) -> float:
        cost = estimate_cost(model, input_tokens, output_tokens, cache_read, cache_write)
        with self._lock:
            self.total_dollars += cost
            self.total_calls += 1
            bucket = self.by_step.setdefault(
                step, {"calls": 0, "input_tokens": 0, "output_tokens": 0, "dollars": 0.0}
            )
            bucket["calls"] += 1
            bucket["input_tokens"] += input_tokens
            bucket["output_tokens"] += output_tokens
            bucket["dollars"] = round(float(bucket["dollars"]) + cost, 6)
            if self.log_path:
                self.log_path.parent.mkdir(parents=True, exist_ok=True)
                with self.log_path.open("a") as f:
                    f.write(
                        json.dumps(
                            {
                                "step": step,
                                "model": model,
                                "input_tokens": input_tokens,
                                "output_tokens": output_tokens,
                                "cache_read": cache_read,
                                "cache_write": cache_write,
                                "dollars": round(cost, 6),
                            }
                        )
                        + "\n"
                    )
        return cost
