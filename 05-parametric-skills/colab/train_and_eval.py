"""Headless GPU training & evaluation runner for Google Colab CLI (`colab run` / `colab exec`).

Runs all student arms on Qwen/Qwen3-8B using Unsloth + TRL with strict assistant-only loss
masking (loss ON only for [Assistant] tool calls & replies; loss OFF for system, user, and
<tool_response> tokens).

Arms evaluated on all 46 held-out eval cases (eval_pilot.jsonl):
1. no_skills                 (base Qwen3-8B, connector schemas only)
2. context_all_skills        (base Qwen3-8B, all 8 SKILL.md + 4 episodic memories in prompt)
3. context_skill_harness     (base Qwen3-8B, skill index + load_skill tool)
4. parametric_raw_sft        (LoRA trained on raw SKILL.md prose only — ablation)
5. parametric_teacher_distill(LoRA trained on verified DeepSeek trajectories, ZERO SKILL.md)
6. hybrid                    (compiled LoRA for skills + episodic memories kept in context)

Usage on Colab VM:
    python colab/train_and_eval.py
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import re
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import torch

if Path("/content/pilot_bundle.zip").exists() and not Path("/content/05-parametric-skills/build/grader.py").exists():
    with zipfile.ZipFile("/content/pilot_bundle.zip", "r") as zf:
        zf.extractall("/content")

STUDY_DIR = (
    Path("/content/05-parametric-skills")
    if Path("/content/05-parametric-skills").exists()
    else Path.cwd()
)
sys.path.insert(0, str(STUDY_DIR / "build"))

from grader import grade_task
from skills import (
    SKILLS,
    render_all_skills_block,
    render_episodic_block,
    render_skill_index_block,
)
from workspace import MockWorkspace, get_tool_schemas

STUDENT_SYSTEM_PROMPT = (
    "You are an enterprise operations assistant. Use the available connectors carefully "
    "to complete the user's request accurately and safely."
)

TOOL_CALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)


def parse_qwen_tool_calls(text: str) -> tuple[str, list[dict[str, Any]]]:
    calls: list[dict[str, Any]] = []
    for idx, m in enumerate(TOOL_CALL_RE.finditer(text)):
        try:
            obj = json.loads(m.group(1))
            name = obj.get("name", "")
            args = obj.get("arguments", {})
            if isinstance(args, str):
                args = json.loads(args)
            calls.append(
                {
                    "id": f"call_{idx}",
                    "type": "function",
                    "function": {"name": name, "arguments": args},
                }
            )
        except Exception:
            continue
    clean_text = TOOL_CALL_RE.sub("", text).strip()
    return clean_text, calls


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="Qwen/Qwen3-8B")
    parser.add_argument("--epochs", type=int, default=int(os.environ.get("EPOCHS", "3")))
    parser.add_argument("--rank", type=int, default=int(os.environ.get("LORA_RANK", "32")))
    parser.add_argument("--lr", type=float, default=float(os.environ.get("LORA_LR", "2e-4")))
    parser.add_argument("--force-4bit", action="store_true")
    parser.add_argument("--skip-raw-sft", action="store_true")
    parser.add_argument("--only-distill", action="store_true", default=os.environ.get("ONLY_DISTILL", "0") == "1")
    args, _unknown = parser.parse_known_args()

    import unsloth  # noqa: F401 — must be imported before trl/transformers/peft
    from unsloth import FastLanguageModel
    from unsloth.chat_templates import train_on_responses_only
    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer

    assert torch.cuda.is_available(), "CUDA GPU required."
    gpu_name = torch.cuda.get_device_name(0)
    vram_gb = torch.cuda.get_device_properties(0).total_memory / 1e9
    load_in_4bit = args.force_4bit or (vram_gb < 22.0)
    model_id = (
        "unsloth/Qwen3-8B-unsloth-bnb-4bit"
        if (load_in_4bit and args.model == "Qwen/Qwen3-8B")
        else args.model
    )
    max_seq_len = 6144
    print(f"GPU: {gpu_name} ({vram_gb:.1f} GB) | model={model_id} | 4bit={load_in_4bit}", flush=True)

    data_dir = STUDY_DIR / "data"
    eval_cases = [
        json.loads(l) for l in (data_dir / "eval_pilot.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()
    ]
    train_distill = [
        json.loads(l)
        for l in (data_dir / "train_teacher_distill.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    train_raw_sft = [
        json.loads(l)
        for l in (data_dir / "train_raw_sft.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    print(
        f"Loaded train_distill={len(train_distill)} | train_raw_sft={len(train_raw_sft)} | eval={len(eval_cases)}",
        flush=True,
    )

    def run_episode(
        active_model: Any,
        tokenizer: Any,
        case: dict[str, Any],
        system_prompt: str,
        include_load_skill: bool = False,
        max_turns: int = 8,
    ) -> dict[str, Any]:
        FastLanguageModel.for_inference(active_model)
        if getattr(active_model, "generation_config", None) is not None:
            active_model.generation_config.max_length = None
        disabled = set(case.get("disabled_tools", []))
        tools = get_tool_schemas(include_load_skill=include_load_skill, disabled_tools=disabled)
        ws = MockWorkspace(seed_state=case.get("workspace_state", {}), disabled_tools=disabled)

        sys_txt = system_prompt
        if case.get("runtime_note"):
            sys_txt = f"{sys_txt}\n\nRUNTIME UPDATE:\n{case['runtime_note']}"

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": sys_txt},
            {"role": "user", "content": case["user_prompt"]},
        ]
        prompt_tokens_total = 0
        completion_tokens_total = 0
        final_reply = ""
        t0 = time.time()

        for _ in range(max_turns):
            rendered = tokenizer.apply_chat_template(
                messages,
                tools=tools,
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            inputs = tokenizer([rendered], return_tensors="pt").to(active_model.device)
            prompt_tokens_total += int(inputs["input_ids"].shape[1])

            with torch.no_grad():
                out = active_model.generate(
                    **inputs,
                    max_new_tokens=512,
                    do_sample=False,
                    temperature=None,
                    top_p=None,
                    pad_token_id=tokenizer.eos_token_id,
                )
            gen_ids = out[0][inputs["input_ids"].shape[1] :]
            completion_tokens_total += int(gen_ids.shape[0])
            gen_text = tokenizer.decode(gen_ids, skip_special_tokens=True).strip()

            clean_text, calls = parse_qwen_tool_calls(gen_text)
            if calls:
                messages.append({"role": "assistant", "content": clean_text, "tool_calls": calls})
                for tc in calls:
                    fn = tc["function"]["name"]
                    fn_args = tc["function"]["arguments"]
                    res = ws.call(fn, fn_args)
                    messages.append({"role": "tool", "name": fn, "content": json.dumps(res)})
            else:
                final_reply = gen_text
                messages.append({"role": "assistant", "content": final_reply})
                break

        grade = grade_task(case, ws, final_reply)
        return {
            "id": case["id"],
            "bucket": case["bucket"],
            "skill_id": case["skill_id"],
            "level": case["level"],
            "passed": grade.passed,
            "failures": grade.failures,
            "tool_sequence": [s.tool for s in ws.trace],
            "turns": len(ws.trace) + 1,
            "prompt_tokens": prompt_tokens_total,
            "completion_tokens": completion_tokens_total,
            "latency_s": round(time.time() - t0, 2),
            "final_reply": final_reply,
        }

    def eval_arm(
        active_model: Any,
        tokenizer: Any,
        arm_name: str,
        system_prompt: str,
        include_load_skill: bool = False,
    ) -> list[dict[str, Any]]:
        rows = []
        for idx, c in enumerate(eval_cases, 1):
            r = run_episode(active_model, tokenizer, c, system_prompt, include_load_skill=include_load_skill)
            rows.append(r)
            if idx % 10 == 0 or idx == len(eval_cases):
                p = sum(x["passed"] for x in rows)
                print(f"[{arm_name}] {idx}/{len(eval_cases)} passed={p}/{idx}", flush=True)
        return rows

    def normalize_for_qwen(row: dict[str, Any], tokenizer: Any) -> dict[str, str]:
        msgs = []
        for m in row["messages"]:
            m2 = dict(m)
            if m2.get("tool_calls"):
                tcs = []
                for tc in m2["tool_calls"]:
                    fn = dict(tc["function"])
                    if isinstance(fn.get("arguments"), str):
                        try:
                            fn["arguments"] = json.loads(fn["arguments"])
                        except Exception:
                            fn["arguments"] = {}
                    tcs.append({"type": "function", "function": fn})
                m2["tool_calls"] = tcs
            msgs.append(m2)
        tools = row.get("tools") or get_tool_schemas(include_load_skill=False)
        text = tokenizer.apply_chat_template(
            msgs, tools=tools, tokenize=False, add_generation_prompt=False, enable_thinking=False
        )
        # CRITICAL QWEN3 FIX:
        # At inference with enable_thinking=False, Qwen3 ALWAYS prepends
        # `<|im_start|>assistant\n<think>\n\n</think>\n\n` on Turn 1.
        # During training, Qwen3's Jinja template omits `<think>\n\n</think>\n\n` on
        # intermediate tool-calling assistant turns, teaching the LoRA to skip tools!
        # Normalize EVERY assistant turn in training to start with `<think>\n\n</think>\n\n`.
        text = re.sub(
            r"<\|im_start\|>assistant\n(?!<think>)",
            "<|im_start|>assistant\n<think>\n\n</think>\n\n",
            text,
        )
        return {"text": text}

    def train_lora(
        train_rows: list[dict[str, Any]], out_dir: str, epochs: int, rank: int, lr: float
    ) -> tuple[Any, Any, float]:
        base_m, tok = FastLanguageModel.from_pretrained(
            model_name=model_id,
            max_seq_length=max_seq_len,
            dtype=None,
            load_in_4bit=load_in_4bit,
        )
        peft_m = FastLanguageModel.get_peft_model(
            base_m,
            r=rank,
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
            lora_alpha=rank,
            lora_dropout=0,
            bias="none",
            use_gradient_checkpointing="unsloth",
            random_state=42,
        )
        ds = Dataset.from_list([normalize_for_qwen(r, tok) for r in train_rows])
        # Pre-training parity check: verify Turn-1 inference prompt matches normalized training prefix!
        infer_probe = tok.apply_chat_template(
            [
                {"role": "system", "content": STUDENT_SYSTEM_PROMPT},
                {"role": "user", "content": "Test prompt"},
            ],
            tools=get_tool_schemas(include_load_skill=False),
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        expected_prefix = "<|im_start|>assistant\n<think>\n\n</think>\n\n"
        assert infer_probe.endswith(expected_prefix), f"Unexpected Qwen3 infer suffix: {infer_probe[-80:]!r}"
        tool_rows = [x["text"] for x in ds if "<tool_call>" in x["text"]]
        if tool_rows:
            assert "<|im_start|>assistant\n<think>\n\n</think>\n\n" in tool_rows[0], "Missing <think> prefix in tool row!"
            bad_turns = re.findall(r"<\|im_start\|>assistant\n(?!<think>)", tool_rows[0])
            assert not bad_turns, f"Found unnormalized assistant turn(s): {bad_turns}"

        trainer = SFTTrainer(
            model=peft_m,
            processing_class=tok,
            train_dataset=ds,
            args=SFTConfig(
                dataset_text_field="text",
                max_length=2560,
                packing=False,
                per_device_train_batch_size=2,
                gradient_accumulation_steps=4,
                num_train_epochs=epochs,
                warmup_steps=5,
                learning_rate=lr,
                logging_steps=10,
                optim="adamw_8bit" if load_in_4bit else "adamw_torch",
                lr_scheduler_type="cosine",
                seed=42,
                output_dir=out_dir,
                report_to="none",
            ),
        )
        trainer = train_on_responses_only(
            trainer,
            instruction_part="<|im_start|>user\n",
            response_part=expected_prefix,
        )
        # Verify tool-call tokens are genuinely unmasked (labels != -100)
        checked_idx = 0
        for j, r in enumerate(train_rows):
            if r.get("tool_sequence"):
                checked_idx = j
                break
        sample = trainer.train_dataset[checked_idx]
        n_total = len(sample["labels"])
        trained_ids = [tok_id for tok_id, lbl in zip(sample["input_ids"], sample["labels"]) if lbl != -100]
        n_trained = len(trained_ids)
        trained_preview = tok.decode(trained_ids, skip_special_tokens=False)
        print(
            f"[{out_dir}] Assistant-only mask (row {checked_idx}): {n_trained}/{n_total} tokens trained ({100*n_trained/n_total:.1f}%)",
            flush=True,
        )
        print(f"[{out_dir}] Trained preview (first 260 chars): {trained_preview[:260]!r}", flush=True)
        if train_rows[checked_idx].get("tool_sequence"):
            assert "<tool_call>" in trained_preview, "BUG: <tool_call> was masked out of training labels!"
        t0 = time.time()
        trainer.train()
        train_s = round(time.time() - t0, 1)
        print(f"[{out_dir}] Finished training in {train_s}s", flush=True)
        peft_m.save_pretrained(out_dir)
        return peft_m, tok, train_s

    out_path = data_dir / "colab_qwen3_8b_results.json"
    all_results: dict[str, Any] = {}
    meta: dict[str, Any] = {"model": model_id, "gpu": gpu_name, "vram_gb": round(vram_gb, 1), "load_in_4bit": load_in_4bit}
    if out_path.exists():
        prev = json.loads(out_path.read_text(encoding="utf-8"))
        all_results.update(prev.get("arms", {}))
        meta.update(prev.get("meta", {}))
        print(f"Resuming from checkpoint with completed arms: {list(all_results.keys())}", flush=True)

    def save_checkpoint() -> None:
        out_path.write_text(json.dumps({"meta": meta, "arms": all_results}, indent=2), encoding="utf-8")

    # --- 1. Base Context Arms ---
    need_base = (not args.only_distill) and any(
        k not in all_results for k in ("no_skills", "context_all_skills", "context_skill_harness")
    )
    if need_base:
        base_model, base_tok = FastLanguageModel.from_pretrained(
            model_name=model_id, max_seq_length=max_seq_len, dtype=None, load_in_4bit=load_in_4bit
        )
        if "no_skills" not in all_results:
            all_results["no_skills"] = eval_arm(base_model, base_tok, "no_skills", STUDENT_SYSTEM_PROMPT)
            save_checkpoint()
        if "context_all_skills" not in all_results:
            all_results["context_all_skills"] = eval_arm(
                base_model,
                base_tok,
                "context_all_skills",
                f"{STUDENT_SYSTEM_PROMPT}\n\n{render_all_skills_block()}\n\n{render_episodic_block()}",
            )
            save_checkpoint()
        if "context_skill_harness" not in all_results:
            all_results["context_skill_harness"] = eval_arm(
                base_model,
                base_tok,
                "context_skill_harness",
                f"{STUDENT_SYSTEM_PROMPT}\n\n{render_skill_index_block()}\n\n{render_episodic_block()}",
                include_load_skill=True,
            )
            save_checkpoint()
        del base_model, base_tok
        gc.collect()
        torch.cuda.empty_cache()

    # --- 2. Prose-only Raw SFT Ablation ---
    if (not args.only_distill) and (not args.skip_raw_sft) and ("parametric_raw_sft" not in all_results):
        raw_m, raw_tok, raw_s = train_lora(train_raw_sft, "lora_raw_sft", epochs=5, rank=16, lr=args.lr)
        meta["raw_sft_train_s"] = raw_s
        all_results["parametric_raw_sft"] = eval_arm(raw_m, raw_tok, "parametric_raw_sft", STUDENT_SYSTEM_PROMPT)
        save_checkpoint()
        del raw_m, raw_tok
        gc.collect()
        torch.cuda.empty_cache()

    # --- 3. Multi-Turn Trajectory Distillation + Hybrid ---
    if "parametric_teacher_distill" not in all_results or "hybrid" not in all_results:
        dist_m, dist_tok, dist_s = train_lora(
            train_distill, "lora_teacher_distill", epochs=args.epochs, rank=args.rank, lr=args.lr
        )
        meta["distill_train_s"] = dist_s
        if "parametric_teacher_distill" not in all_results:
            all_results["parametric_teacher_distill"] = eval_arm(
                dist_m, dist_tok, "parametric_teacher_distill", STUDENT_SYSTEM_PROMPT
            )
            save_checkpoint()
        if "hybrid" not in all_results:
            all_results["hybrid"] = eval_arm(
                dist_m, dist_tok, "hybrid", f"{STUDENT_SYSTEM_PROMPT}\n\n{render_episodic_block()}"
            )
            save_checkpoint()
    print(f"\nSaved full results to {out_path}\n", flush=True)

    # --- Scoreboard ---
    arms = list(all_results.keys())
    print(f"{'Arm':28s} | {'Core(25)':>8s} | {'Comp(3)':>7s} | {'Fluid(6)':>8s} | {'Neg(8)':>6s} | {'Epis(4)':>7s} | {'AvgTok':>6s} | {'Turns':>5s}")
    print("-" * 98)
    for arm in arms:
        rows = all_results[arm]
        by_b: dict[str, list[bool]] = defaultdict(list)
        for r in rows:
            by_b[r["bucket"]].append(r["passed"])

        def pct(b: str) -> str:
            vals = by_b[b]
            return f"{100*sum(vals)/max(1,len(vals)):5.1f}%" if vals else "  n/a "

        avg_tok = sum(r["prompt_tokens"] for r in rows) / max(1, len(rows))
        avg_turns = sum(r["turns"] for r in rows) / max(1, len(rows))
        print(
            f"{arm:28s} | {pct('core_skills'):>8s} | {pct('composition'):>7s} | {pct('fluidity'):>8s} | "
            f"{pct('negative_controls'):>6s} | {pct('episodic_controls'):>7s} | {avg_tok:6.0f} | {avg_turns:5.2f}"
        )

    print("\n--- Breakdown by Core Skill / Procedural Level ---")
    header = f"{'Skill':24s} | " + " | ".join(f"{a[:12]:>12s}" for a in arms)
    print(header)
    print("-" * len(header))
    for s in SKILLS:
        cells = []
        for arm in arms:
            sub = [r["passed"] for r in all_results[arm] if r["bucket"] == "core_skills" and r["skill_id"] == s.id]
            cells.append(f"{sum(sub)}/{len(sub)} ({100*sum(sub)/max(1,len(sub)):3.0f}%)")
        print(f"{s.id:24s} | " + " | ".join(f"{c:>12s}" for c in cells))


if __name__ == "__main__":
    main()
