"""Preflight check for OpenRouter key, distillable model catalog, and tool calling.

Usage:
    uv run python build/check_openrouter.py
    uv run python build/check_openrouter.py --model deepseek/deepseek-v4.1-flash
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

STUDY_DIR = Path(__file__).resolve().parent.parent
OPENROUTER_BASE = "https://openrouter.ai/api/v1"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model",
        default="deepseek/deepseek-v4.1-flash",
        help="Model slug to smoke-test with enforce_distillable_text=true",
    )
    parser.add_argument(
        "--list-only",
        action="store_true",
        help="Only query the free /models catalog without sending a test completion",
    )
    args = parser.parse_args()

    load_dotenv(STUDY_DIR / ".env")
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key or api_key.startswith("paste-"):
        raise SystemExit(
            f"Missing OPENROUTER_API_KEY. Copy {STUDY_DIR / '.env.example'} to "
            f"{STUDY_DIR / '.env'} and paste your key."
        )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "HTTP-Referer": "https://github.com/taylor-ortiz/micro-research",
        "X-Title": "micro-research 05-parametric-skills",
    }

    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{OPENROUTER_BASE}/models", headers=headers)
        resp.raise_for_status()
        models = resp.json().get("data", [])

        candidates = []
        for m in models:
            mid = m.get("id", "")
            params = set(m.get("supported_parameters") or [])
            if "tools" not in params:
                continue
            if any(mid.startswith(p) for p in ("deepseek/", "qwen/")):
                pricing = m.get("pricing") or {}
                candidates.append(
                    {
                        "id": mid,
                        "prompt_per_1m": round(float(pricing.get("prompt", 0) or 0) * 1e6, 3),
                        "completion_per_1m": round(
                            float(pricing.get("completion", 0) or 0) * 1e6, 3
                        ),
                        "context_length": m.get("context_length"),
                    }
                )

        print(f"Found {len(candidates)} DeepSeek/Qwen tool-calling models on OpenRouter.")
        for c in candidates[:15]:
            print(
                f"  - {c['id']:40s}  in=${c['prompt_per_1m']}/1M  out=${c['completion_per_1m']}/1M"
            )

        if args.list_only:
            return

        print(f"\nSmoke-testing {args.model} with enforce_distillable_text=true + tool call...")
        payload = {
            "model": args.model,
            "messages": [
                {"role": "user", "content": "Check the weather in Denver using the tool."}
            ],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "get_weather",
                        "description": "Look up current weather for a city.",
                        "parameters": {
                            "type": "object",
                            "properties": {"city": {"type": "string"}},
                            "required": ["city"],
                        },
                    },
                }
            ],
            "provider": {"enforce_distillable_text": True},
            "max_tokens": 128,
            "temperature": 0,
        }
        r = client.post(f"{OPENROUTER_BASE}/chat/completions", headers=headers, json=payload)
        if r.status_code != 200:
            print(f"HTTP {r.status_code}: {r.text}")
            raise SystemExit(1)

        data = r.json()
        msg = data["choices"][0]["message"]
        print("OK! Model responded via distillable provider:", data.get("provider"))
        print("Tool calls:", json.dumps(msg.get("tool_calls"), indent=2))
        print("Usage:", data.get("usage"))


if __name__ == "__main__":
    main()
