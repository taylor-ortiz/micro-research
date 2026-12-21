"""Staged, crash-proof A100 Sample-Efficiency Sweep for Qwen/Qwen3-8B (clean bf16 LoRA).

Runs one short stage per `colab exec` call (controlled by env var `SWEEP_STAGE`) so no
single call ever risks a websocket timeout, and dumps each stage's full JSON cleanly
(including per-item failures and tool traces!) so we retrieve every result immediately.

Stages:
  SWEEP_STAGE=context   -> Base Qwen3-8B (bf16): no_skills, context_all_skills, context_oracle_skill
  SWEEP_STAGE=scale_18  -> LoRA trained on 18/skill + 45 neg + 12 epis (=201 traces), eval distill
  SWEEP_STAGE=scale_40  -> LoRA trained on 40/skill + 100 neg + 12 epis (=432 traces), eval distill
  SWEEP_STAGE=scale_80  -> LoRA trained on 80/skill + 200 neg + 12 epis (=852 traces), eval distill + hybrid
"""

from __future__ import annotations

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

if Path("/content/scaling_bundle.zip").exists() and not Path("/content/05-parametric-skills/data/train_scaling_80.jsonl").exists():
    with zipfile.ZipFile("/content/scaling_bundle.zip", "r") as zf:
        zf.extractall("/content")

STUDY_DIR = (
    Path("/content/05-parametric-skills")
    if Path("/content/05-parametric-skills").exists()
    else Path.cwd()
)
sys.path.insert(0, str(STUDY_DIR / "build"))

from grader import grade_task
from skills import (
    SKILL_BY_ID,
    SKILLS,
    render_all_skills_block,
    render_episodic_block,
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


def slice_dataset(all_rows: list[dict[str, Any]], per_skill: int, n_neg: int) -> list[dict[str, Any]]:
    """Take a clean nested slice: first `per_skill` per skill (by skill_index), first `n_neg` negatives, all episodic."""
    out = []
    for r in all_rows:
        sid = r["skill_id"]
        sidx = int(r.get("skill_index", 0))
        if sid in SKILL_BY_ID:
            if sidx < per_skill:
                out.append(r)
        elif sid == "negative_control":
            if sidx < n_neg:
                out.append(r)
        else:
            out.append(r)
    return out


def main() -> None:
    import unsloth  # noqa: F401
    from unsloth import FastLanguageModel
    from unsloth.chat_templates import train_on_responses_only
    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer

    stage = os.environ.get("SWEEP_STAGE", "context").strip()
    epochs = int(os.environ.get("EPOCHS", "3"))
    rank = int(os.environ.get("LORA_RANK", "32"))
    lr = float(os.environ.get("LORA_LR", "1.5e-4"))

    assert torch.cuda.is_available(), "CUDA GPU required."
    gpu_name = torch.cuda.get_device_name(0)
    vram_gb = torch.cuda.get_device_properties(0).total_memory / 1e9
    load_in_4bit = vram_gb < 35.0
    model_id = "unsloth/Qwen3-8B-unsloth-bnb-4bit" if load_in_4bit else "Qwen/Qwen3-8B"
    max_seq_len = 6144
    print(f"=== STAGE={stage} | GPU={gpu_name} ({vram_gb:.1f} GB) | model={model_id} | 4bit={load_in_4bit} ===", flush=True)

    data_dir = STUDY_DIR / "data"
    eval_cases = [
        json.loads(l) for l in (data_dir / "eval_pilot.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()
    ]
    all_train = [
        json.loads(l) for l in (data_dir / "train_scaling_80.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()
    ]

    def run_episode(
        active_model: Any,
        tokenizer: Any,
        case: dict[str, Any],
        system_prompt: str,
        max_turns: int = 8,
    ) -> dict[str, Any]:
        FastLanguageModel.for_inference(active_model)
        if getattr(active_model, "generation_config", None) is not None:
            active_model.generation_config.max_length = None
        disabled = set(case.get("disabled_tools", []))
        tools = get_tool_schemas(include_load_skill=False, disabled_tools=disabled)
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
        }

    def eval_arm(active_model: Any, tokenizer: Any, arm_name: str, prompt_fn: Any) -> list[dict[str, Any]]:
        rows = []
        t0 = time.time()
        for idx, c in enumerate(eval_cases, 1):
            sys_p = prompt_fn(c)
            r = run_episode(active_model, tokenizer, c, sys_p)
            rows.append(r)
            if idx % 15 == 0 or idx == len(eval_cases):
                p = sum(x["passed"] for x in rows)
                print(f"  [{arm_name}] {idx}/{len(eval_cases)} passed={p}/{idx} ({time.time()-t0:.1f}s)", flush=True)
        return rows

    def print_arm_summary(arm_name: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
        by_b: dict[str, list[bool]] = defaultdict(list)
        by_s: dict[str, list[bool]] = defaultdict(list)
        for r in rows:
            by_b[r["bucket"]].append(r["passed"])
            if r["bucket"] == "core_skills":
                by_s[r["skill_id"]].append(r["passed"])
        def pct(vals: list[bool]) -> float:
            return round(100.0 * sum(vals) / max(1, len(vals)), 1)
        summary = {
            "core_pct": pct(by_b["core_skills"]),
            "comp_pct": pct(by_b["composition"]),
            "fluid_pct": pct(by_b["fluidity"]),
            "neg_pct": pct(by_b["negative_controls"]),
            "epis_pct": pct(by_b["episodic_controls"]),
            "avg_prompt_tokens": round(sum(r["prompt_tokens"] for r in rows) / max(1, len(rows))),
            "avg_turns": round(sum(r["turns"] for r in rows) / max(1, len(rows)), 2),
            "by_skill": {s.id: [sum(by_s[s.id]), len(by_s[s.id])] for s in SKILLS},
        }
        print(
            f"SUMMARY [{arm_name:24s}] Core={summary['core_pct']:5.1f}% | Comp={summary['comp_pct']:5.1f}% | "
            f"Fluid={summary['fluid_pct']:5.1f}% | Neg={summary['neg_pct']:5.1f}% | Epis={summary['epis_pct']:5.1f}% | "
            f"Tok={summary['avg_prompt_tokens']} | Turns={summary['avg_turns']}",
            flush=True,
        )
        print("  By skill:", summary["by_skill"], flush=True)
        # Print failure breakdown for core_skills so we can see exact failure modes!
        fails = [(r["id"], r["skill_id"], r["tool_sequence"], r["failures"]) for r in rows if not r["passed"]]
        print(f"  Failures ({len(fails)}):", flush=True)
        for fid, fsid, fseq, flist in fails[:15]:
            print(f"    - {fid} ({fsid}): seq={fseq} fails={flist}", flush=True)
        return summary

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
        text = re.sub(
            r"<\|im_start\|>assistant\n(?!<think>)",
            "<|im_start|>assistant\n<think>\n\n</think>\n\n",
            text,
        )
        return {"text": text}

    def train_lora(train_rows: list[dict[str, Any]], out_dir: str) -> tuple[Any, Any, float]:
        base_m, tok = FastLanguageModel.from_pretrained(
            model_name=model_id, max_seq_length=max_seq_len, dtype=None, load_in_4bit=load_in_4bit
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
        expected_prefix = "<|im_start|>assistant\n<think>\n\n</think>\n\n"
        infer_probe = tok.apply_chat_template(
            [{"role": "system", "content": STUDENT_SYSTEM_PROMPT}, {"role": "user", "content": "Test"}],
            tools=get_tool_schemas(include_load_skill=False),
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        assert infer_probe.endswith(expected_prefix), f"Infer prefix mismatch: {infer_probe[-60:]!r}"

        trainer = SFTTrainer(
            model=peft_m,
            processing_class=tok,
            train_dataset=ds,
            args=SFTConfig(
                dataset_text_field="text",
                max_length=2560,
                packing=False,
                per_device_train_batch_size=4 if vram_gb >= 35.0 else 2,
                gradient_accumulation_steps=2 if vram_gb >= 35.0 else 4,
                num_train_epochs=epochs,
                warmup_steps=5,
                learning_rate=lr,
                logging_steps=10,
                optim="adamw_torch" if not load_in_4bit else "adamw_8bit",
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
        # Verify tool_call tokens are unmasked
        chk_idx = next((i for i, r in enumerate(train_rows) if r.get("tool_sequence")), 0)
        sample = trainer.train_dataset[chk_idx]
        trained_ids = [tid for tid, lbl in zip(sample["input_ids"], sample["labels"]) if lbl != -100]
        preview = tok.decode(trained_ids, skip_special_tokens=False)
        print(f"[{out_dir}] Mask check: {len(trained_ids)}/{len(sample['labels'])} trained | has <tool_call>={'<tool_call>' in preview}", flush=True)
        assert "<tool_call>" in preview, "BUG: <tool_call> masked out!"

        t0 = time.time()
        trainer.train()
        train_s = round(time.time() - t0, 1)
        print(f"[{out_dir}] Trained {len(train_rows)} traces in {train_s}s", flush=True)

        # 2-case live smoke test right after training
        smoke_cases = [c for c in eval_cases if c["id"] in ("eval_bill_501_hitl", "eval_hunt_3hop")]
        for sc in smoke_cases:
            sr = run_episode(peft_m, tok, sc, STUDENT_SYSTEM_PROMPT)
            print(f"  [SMOKE] {sc['id']}: passed={sr['passed']} seq={sr['tool_sequence']} fails={sr['failures']}", flush=True)

        return peft_m, tok, train_s

    stage_out: dict[str, Any] = {
        "stage": stage,
        "meta": {"model": model_id, "gpu": gpu_name, "vram_gb": round(vram_gb, 1), "4bit": load_in_4bit, "epochs": epochs, "rank": rank, "lr": lr},
        "summaries": {},
        "arms": {},
    }

    if stage == "context":
        m, tok = FastLanguageModel.from_pretrained(
            model_name=model_id, max_seq_length=max_seq_len, dtype=None, load_in_4bit=load_in_4bit
        )
        all_sys = f"{STUDENT_SYSTEM_PROMPT}\n\n{render_all_skills_block()}\n\n{render_episodic_block()}"

        def oracle_prompt(case: dict[str, Any]) -> str:
            sid = case["skill_id"]
            if case["bucket"] == "episodic_controls":
                return f"{STUDENT_SYSTEM_PROMPT}\n\n{render_episodic_block()}"
            if case["bucket"] == "negative_controls":
                return STUDENT_SYSTEM_PROMPT
            if "+" in sid:
                parts = [SKILL_BY_ID[p].skill_md.strip() for p in sid.split("+") if p in SKILL_BY_ID]
                return STUDENT_SYSTEM_PROMPT + "\n\n" + "\n\n---\n".join(parts)
            if sid in SKILL_BY_ID:
                return f"{STUDENT_SYSTEM_PROMPT}\n\n{SKILL_BY_ID[sid].skill_md.strip()}"
            return STUDENT_SYSTEM_PROMPT

        for arm_name, pfn in [
            ("no_skills", lambda _c: STUDENT_SYSTEM_PROMPT),
            ("context_all_skills", lambda _c: all_sys),
            ("context_oracle_skill", oracle_prompt),
        ]:
            rows = eval_arm(m, tok, arm_name, pfn)
            stage_out["arms"][arm_name] = rows
            stage_out["summaries"][arm_name] = print_arm_summary(arm_name, rows)
        del m, tok

    elif stage in ("scale_18", "scale_40", "scale_80"):
        cfg = {"scale_18": (18, 45), "scale_40": (40, 100), "scale_80": (80, 200)}[stage]
        sub_rows = slice_dataset(all_train, per_skill=cfg[0], n_neg=cfg[1])
        print(f"Sliced {len(sub_rows)} traces for {stage} ({cfg[0]}/skill + {cfg[1]} neg + episodic)", flush=True)
        stage_out["meta"]["train_count"] = len(sub_rows)
        m, tok, train_s = train_lora(sub_rows, f"lora_{stage}")
        stage_out["meta"]["train_s"] = train_s

        rows = eval_arm(m, tok, f"distill_{cfg[0]}", lambda _c: STUDENT_SYSTEM_PROMPT)
        stage_out["arms"][f"distill_{cfg[0]}"] = rows
        stage_out["summaries"][f"distill_{cfg[0]}"] = print_arm_summary(f"distill_{cfg[0]}", rows)

        if stage == "scale_80":
            hyb_sys = f"{STUDENT_SYSTEM_PROMPT}\n\n{render_episodic_block()}"
            h_rows = eval_arm(m, tok, "hybrid_80", lambda _c: hyb_sys)
            stage_out["arms"]["hybrid_80"] = h_rows
            stage_out["summaries"]["hybrid_80"] = print_arm_summary("hybrid_80", h_rows)
        del m, tok
    else:
        raise ValueError(f"Unknown SWEEP_STAGE: {stage}")

    gc.collect()
    torch.cuda.empty_cache()

    out_file = data_dir / f"sweep_{stage}.json"
    out_file.write_text(json.dumps(stage_out, indent=2), encoding="utf-8")
    print(f"\n<<<STAGE_JSON_START:{stage}>>>", flush=True)
    print(json.dumps({"stage": stage, "meta": stage_out["meta"], "summaries": stage_out["summaries"], "arms": stage_out["arms"]}), flush=True)
    print(f"<<<STAGE_JSON_END:{stage}>>>", flush=True)


if __name__ == "__main__":
    main()
