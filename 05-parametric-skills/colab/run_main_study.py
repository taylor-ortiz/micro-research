"""Staged, crash-proof Colab GPU runner for the 16-Skill Main Study + Skill-Churn Test.

Runs one clean stage per `colab exec` call (controlled by env var `MAIN_STAGE`) so every stage
finishes safely inside timeouts, prints dual metrics (Strict All-In + Procedural Tool Pass),
and emits complete per-item JSON between `<<<MAIN_JSON_START:...>>>` markers for zero-loss capture.

Stages:
  MAIN_STAGE=context_base    -> Base Qwen3-8B on eval_main (84): no_skills, context_all_skills, context_skill_harness, context_oracle_skill
  MAIN_STAGE=raw_sft         -> Prose-only SFT ablation on eval_main (84)
  MAIN_STAGE=distill_main    -> Train 16-skill LoRA (2,484 traces, 2 epochs, r=32) + eval distill_16 & hybrid_16 on eval_main (84)
  MAIN_STAGE=churn_eval      -> Skill-Churn Test on eval_churn (24: 12 swapped + 12 retained):
                                (a) context_all_skills_updated (instant SKILL.md edit)
                                (b) distill_16_stale (before any update — floor on swapped skills)
                                (c) lora_incremental_patch (fast patch on ONLY the 4 swapped skills' 320 new traces!)
  MAIN_STAGE=churn_recompile -> Full sleep-time LoRA recompile (fresh LoRA on 12 unchanged + 4 updated skills) on eval_churn (24)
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

if Path("/content/main_bundle.zip").exists() and not Path("/content/05-parametric-skills/data/train_main_16x120.jsonl").exists():
    with zipfile.ZipFile("/content/main_bundle.zip", "r") as zf:
        zf.extractall("/content")

STUDY_DIR = (
    Path("/content/05-parametric-skills")
    if Path("/content/05-parametric-skills").exists()
    else Path.cwd()
)
sys.path.insert(0, str(STUDY_DIR / "main"))

from grader_16 import grade_task_16
from skills_16 import (
    CHURN_SKILL_IDS,
    SKILL_16_BY_ID,
    SKILLS_16,
    render_all_skills_block,
    render_episodic_block,
    render_skill_index_block,
)
from workspace_16 import MockWorkspace16, get_tool_schemas_16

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
            calls.append({"id": f"call_{idx}", "type": "function", "function": {"name": name, "arguments": args}})
        except Exception:
            continue
    return TOOL_CALL_RE.sub("", text).strip(), calls


def main() -> None:
    import unsloth  # noqa: F401
    from unsloth import FastLanguageModel
    from unsloth.chat_templates import train_on_responses_only
    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer

    stage = os.environ.get("MAIN_STAGE", "context_base").strip()
    epochs = int(os.environ.get("EPOCHS", "2"))
    rank = int(os.environ.get("LORA_RANK", "32"))
    lr = float(os.environ.get("LORA_LR", "1.5e-4"))

    assert torch.cuda.is_available(), "CUDA GPU required."
    gpu_name = torch.cuda.get_device_name(0)
    vram_gb = torch.cuda.get_device_properties(0).total_memory / 1e9
    load_in_4bit = vram_gb < 35.0
    model_id = "unsloth/Qwen3-8B-unsloth-bnb-4bit" if load_in_4bit else "Qwen/Qwen3-8B"
    max_seq_len = 10240  # comfortably fits all 16 SKILL.md docs + 35 tool schemas + multi-turn trace
    print(f"=== MAIN_STAGE={stage} | GPU={gpu_name} ({vram_gb:.1f} GB) | model={model_id} | 4bit={load_in_4bit} ===", flush=True)

    data_dir = STUDY_DIR / "data"
    eval_main = [json.loads(l) for l in (data_dir / "eval_main.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    eval_churn = [json.loads(l) for l in (data_dir / "eval_churn.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    train_main = [json.loads(l) for l in (data_dir / "train_main_16x120.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    train_churn = [json.loads(l) for l in (data_dir / "train_churn_swapped.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    train_raw = [json.loads(l) for l in (data_dir / "train_main_raw_sft.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    def run_episode(
        active_model: Any,
        tokenizer: Any,
        case: dict[str, Any],
        system_prompt: str,
        include_load_skill: bool = False,
        use_churn_twins: bool = False,
        max_turns: int = 8,
    ) -> dict[str, Any]:
        FastLanguageModel.for_inference(active_model)
        if getattr(active_model, "generation_config", None) is not None:
            active_model.generation_config.max_length = None
        disabled = set(case.get("disabled_tools", []))
        tools = get_tool_schemas_16(include_load_skill=include_load_skill, disabled_tools=disabled)
        ws = MockWorkspace16(seed_state=case.get("workspace_state", {}), disabled_tools=disabled, use_churn_twins=use_churn_twins)

        sys_txt = system_prompt if not case.get("runtime_note") else f"{system_prompt}\n\nRUNTIME UPDATE:\n{case['runtime_note']}"
        messages: list[dict[str, Any]] = [{"role": "system", "content": sys_txt}, {"role": "user", "content": case["user_prompt"]}]
        ptok, ctok = 0, 0
        final_reply = ""
        t0 = time.time()

        for _ in range(max_turns):
            rendered = tokenizer.apply_chat_template(messages, tools=tools, tokenize=False, add_generation_prompt=True, enable_thinking=False)
            inputs = tokenizer([rendered], return_tensors="pt").to(active_model.device)
            ptok += int(inputs["input_ids"].shape[1])
            with torch.no_grad():
                out = active_model.generate(**inputs, max_new_tokens=512, do_sample=False, temperature=None, top_p=None, pad_token_id=tokenizer.eos_token_id)
            gen_ids = out[0][inputs["input_ids"].shape[1] :]
            ctok += int(gen_ids.shape[0])
            gen_text = tokenizer.decode(gen_ids, skip_special_tokens=True).strip()
            clean_txt, calls = parse_qwen_tool_calls(gen_text)
            if calls:
                messages.append({"role": "assistant", "content": clean_txt, "tool_calls": calls})
                for tc in calls:
                    fn, fargs = tc["function"]["name"], tc["function"]["arguments"]
                    res = ws.call(fn, fargs)
                    messages.append({"role": "tool", "name": fn, "content": json.dumps(res)})
            else:
                final_reply = gen_text
                messages.append({"role": "assistant", "content": final_reply})
                break

        g = grade_task_16(case, ws, final_reply)
        return {
            "id": case["id"],
            "bucket": case["bucket"],
            "skill_id": case["skill_id"],
            "level": case["level"],
            "passed": g.passed,
            "procedural_passed": g.procedural_passed,
            "failures": g.failures,
            "procedural_failures": g.procedural_failures,
            "tool_sequence": [s.tool for s in ws.trace],
            "turns": len(ws.trace) + 1,
            "prompt_tokens": ptok,
            "completion_tokens": ctok,
            "latency_s": round(time.time() - t0, 2),
        }

    def eval_arm(
        active_model: Any,
        tokenizer: Any,
        arm_name: str,
        cases: list[dict[str, Any]],
        prompt_fn: Any,
        include_load_skill: bool = False,
        use_churn_twins: bool = False,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        rows = []
        t0 = time.time()
        for idx, c in enumerate(cases, 1):
            r = run_episode(active_model, tokenizer, c, prompt_fn(c), include_load_skill=include_load_skill, use_churn_twins=use_churn_twins)
            rows.append(r)
            if idx % 20 == 0 or idx == len(cases):
                sp = sum(x["passed"] for x in rows)
                pp = sum(x["procedural_passed"] for x in rows)
                print(f"  [{arm_name}] {idx}/{len(cases)} strict={sp}/{idx} proc={pp}/{idx} ({time.time()-t0:.1f}s)", flush=True)

        by_b_s: dict[str, list[bool]] = defaultdict(list)
        by_b_p: dict[str, list[bool]] = defaultdict(list)
        by_sk_s: dict[str, list[bool]] = defaultdict(list)
        by_sk_p: dict[str, list[bool]] = defaultdict(list)
        for r in rows:
            by_b_s[r["bucket"]].append(r["passed"])
            by_b_p[r["bucket"]].append(r["procedural_passed"])
            if r["bucket"] in ("core_skills", "churn_swapped", "churn_retained"):
                by_sk_s[r["skill_id"]].append(r["passed"])
                by_sk_p[r["skill_id"]].append(r["procedural_passed"])

        def pct(vals: list[bool]) -> float:
            return round(100.0 * sum(vals) / max(1, len(vals)), 1)

        summary = {
            "buckets_strict": {b: pct(v) for b, v in by_b_s.items()},
            "buckets_proc": {b: pct(v) for b, v in by_b_p.items()},
            "avg_prompt_tokens": round(sum(r["prompt_tokens"] for r in rows) / max(1, len(rows))),
            "avg_turns": round(sum(r["turns"] for r in rows) / max(1, len(rows)), 2),
            "by_skill_strict": {k: [sum(v), len(v)] for k, v in sorted(by_sk_s.items())},
            "by_skill_proc": {k: [sum(v), len(v)] for k, v in sorted(by_sk_p.items())},
        }
        print(f"SUMMARY [{arm_name}] strict={summary['buckets_strict']} | proc={summary['buckets_proc']} | tok={summary['avg_prompt_tokens']} | turns={summary['avg_turns']}", flush=True)
        return rows, summary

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
        tools = row.get("tools") or get_tool_schemas_16(include_load_skill=False)
        text = tokenizer.apply_chat_template(msgs, tools=tools, tokenize=False, add_generation_prompt=False, enable_thinking=False)
        text = re.sub(r"<\|im_start\|>assistant\n(?!<think>)", "<|im_start|>assistant\n<think>\n\n</think>\n\n", text)
        return {"text": text}

    def train_lora(
        train_rows: list[dict[str, Any]],
        out_dir: str,
        num_epochs: int,
        lora_r: int,
        learning_rate: float,
        init_adapter_dir: str | None = None,
    ) -> tuple[Any, Any, float]:
        if init_adapter_dir:
            peft_m, tok = FastLanguageModel.from_pretrained(
                model_name=init_adapter_dir, max_seq_length=max_seq_len, dtype=None, load_in_4bit=load_in_4bit
            )
            FastLanguageModel.for_training(peft_m)
        else:
            base_m, tok = FastLanguageModel.from_pretrained(
                model_name=model_id, max_seq_length=max_seq_len, dtype=None, load_in_4bit=load_in_4bit
            )
            peft_m = FastLanguageModel.get_peft_model(
                base_m,
                r=lora_r,
                target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
                lora_alpha=lora_r,
                lora_dropout=0,
                bias="none",
                use_gradient_checkpointing="unsloth",
                random_state=42,
            )

        ds = Dataset.from_list([normalize_for_qwen(r, tok) for r in train_rows])
        expected_prefix = "<|im_start|>assistant\n<think>\n\n</think>\n\n"
        infer_probe = tok.apply_chat_template(
            [{"role": "system", "content": STUDENT_SYSTEM_PROMPT}, {"role": "user", "content": "Test"}],
            tools=get_tool_schemas_16(include_load_skill=False),
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        assert infer_probe.endswith(expected_prefix), f"Infer prefix mismatch: {infer_probe[-60:]!r}"

        bs = 4 if vram_gb >= 35.0 else 2
        ga = 2 if vram_gb >= 35.0 else 4
        trainer = SFTTrainer(
            model=peft_m,
            processing_class=tok,
            train_dataset=ds,
            args=SFTConfig(
                dataset_text_field="text",
                max_length=3584,  # 35 tool schemas + multi-turn trace fits cleanly without truncation!
                packing=False,
                per_device_train_batch_size=bs,
                gradient_accumulation_steps=ga,
                num_train_epochs=num_epochs,
                warmup_steps=10,
                learning_rate=learning_rate,
                logging_steps=20,
                optim="adamw_torch" if not load_in_4bit else "adamw_8bit",
                lr_scheduler_type="cosine",
                seed=42,
                output_dir=out_dir,
                save_strategy="epoch",
                report_to="none",
            ),
        )
        trainer = train_on_responses_only(trainer, instruction_part="<|im_start|>user\n", response_part=expected_prefix)
        chk_idx = next((i for i, r in enumerate(train_rows) if r.get("tool_sequence")), 0)
        sample = trainer.train_dataset[chk_idx]
        t_ids = [tid for tid, lbl in zip(sample["input_ids"], sample["labels"]) if lbl != -100]
        prev = tok.decode(t_ids, skip_special_tokens=False)
        print(f"[{out_dir}] Mask check: {len(t_ids)}/{len(sample['labels'])} trained | has <tool_call>={'<tool_call>' in prev}", flush=True)
        if train_rows[chk_idx].get("tool_sequence"):
            assert "<tool_call>" in prev, "BUG: <tool_call> masked out!"

        t0 = time.time()
        trainer.train()
        train_s = round(time.time() - t0, 1)
        print(f"[{out_dir}] Finished training {len(train_rows)} traces in {train_s}s", flush=True)
        peft_m.save_pretrained(out_dir)
        tok.save_pretrained(out_dir)
        return peft_m, tok, train_s

    stage_out: dict[str, Any] = {
        "stage": stage,
        "meta": {"model": model_id, "gpu": gpu_name, "vram_gb": round(vram_gb, 1), "4bit": load_in_4bit, "epochs": epochs, "rank": rank, "lr": lr},
        "summaries": {},
        "arms": {},
    }

    if stage == "context_base":
        m, tok = FastLanguageModel.from_pretrained(model_name=model_id, max_seq_length=max_seq_len, dtype=None, load_in_4bit=load_in_4bit)
        all_sys = f"{STUDENT_SYSTEM_PROMPT}\n\n{render_all_skills_block(False)}\n\n{render_episodic_block()}"
        idx_sys = f"{STUDENT_SYSTEM_PROMPT}\n\n{render_skill_index_block()}\n\n{render_episodic_block()}"

        def oracle_fn(case: dict[str, Any]) -> str:
            sid = case["skill_id"]
            if case["bucket"] == "episodic_controls":
                return f"{STUDENT_SYSTEM_PROMPT}\n\n{render_episodic_block()}"
            if case["bucket"] == "negative_controls":
                return STUDENT_SYSTEM_PROMPT
            if "+" in sid:
                parts = [SKILL_16_BY_ID[p].skill_md.strip() for p in sid.split("+") if p in SKILL_16_BY_ID]
                return STUDENT_SYSTEM_PROMPT + "\n\n" + "\n\n---\n".join(parts)
            if sid in SKILL_16_BY_ID:
                return f"{STUDENT_SYSTEM_PROMPT}\n\n{SKILL_16_BY_ID[sid].skill_md.strip()}"
            return STUDENT_SYSTEM_PROMPT

        for name, fn, inc_ls in [
            ("no_skills", lambda _c: STUDENT_SYSTEM_PROMPT, False),
            ("context_all_skills", lambda _c: all_sys, False),
            ("context_skill_harness", lambda _c: idx_sys, True),
            ("context_oracle_skill", oracle_fn, False),
        ]:
            rows, summ = eval_arm(m, tok, name, eval_main, fn, include_load_skill=inc_ls)
            stage_out["arms"][name] = rows
            stage_out["summaries"][name] = summ
        del m, tok

    elif stage == "raw_sft":
        m, tok, ts = train_lora(train_raw, "/content/lora_main_raw_sft", num_epochs=5, lora_r=16, learning_rate=2e-4)
        stage_out["meta"]["train_s"] = ts
        rows, summ = eval_arm(m, tok, "parametric_raw_sft", eval_main, lambda _c: STUDENT_SYSTEM_PROMPT)
        stage_out["arms"]["parametric_raw_sft"] = rows
        stage_out["summaries"]["parametric_raw_sft"] = summ
        del m, tok

    elif stage == "distill_main":
        m, tok, ts = train_lora(train_main, "/content/lora_main_16", num_epochs=epochs, lora_r=rank, learning_rate=lr)
        stage_out["meta"]["train_s"] = ts
        stage_out["meta"]["train_count"] = len(train_main)
        rows, summ = eval_arm(m, tok, "distill_16", eval_main, lambda _c: STUDENT_SYSTEM_PROMPT)
        stage_out["arms"]["distill_16"] = rows
        stage_out["summaries"]["distill_16"] = summ

        hyb_sys = f"{STUDENT_SYSTEM_PROMPT}\n\n{render_episodic_block()}"
        hrows, hsumm = eval_arm(m, tok, "hybrid_16", eval_main, lambda _c: hyb_sys)
        stage_out["arms"]["hybrid_16"] = hrows
        stage_out["summaries"]["hybrid_16"] = hsumm
        del m, tok

    elif stage == "churn_eval":
        # (a) Instant SKILL.md edit (base model reading updated SKILL.md docs)
        bm, btok = FastLanguageModel.from_pretrained(model_name=model_id, max_seq_length=max_seq_len, dtype=None, load_in_4bit=load_in_4bit)
        upd_sys = f"{STUDENT_SYSTEM_PROMPT}\n\n{render_all_skills_block(use_churn_twins=True)}\n\n{render_episodic_block()}"
        r_ctx, s_ctx = eval_arm(bm, btok, "churn_context_edit", eval_churn, lambda _c: upd_sys, use_churn_twins=True)
        stage_out["arms"]["churn_context_edit"] = r_ctx
        stage_out["summaries"]["churn_context_edit"] = s_ctx
        del bm, btok
        gc.collect()
        torch.cuda.empty_cache()

        # (b) Stale compiled LoRA (before any update)
        sm, stok = FastLanguageModel.from_pretrained(model_name="/content/lora_main_16", max_seq_length=max_seq_len, dtype=None, load_in_4bit=load_in_4bit)
        r_stale, s_stale = eval_arm(sm, stok, "churn_lora_stale", eval_churn, lambda _c: STUDENT_SYSTEM_PROMPT, use_churn_twins=True)
        stage_out["arms"]["churn_lora_stale"] = r_stale
        stage_out["summaries"]["churn_lora_stale"] = s_stale
        del sm, stok
        gc.collect()
        torch.cuda.empty_cache()

        # (c) Incremental LoRA Patch: fine-tune existing /content/lora_main_16 on ONLY the 4 swapped skills' new traces!
        pm, ptok, pts = train_lora(
            train_churn,
            "/content/lora_churn_patch",
            num_epochs=3,
            lora_r=rank,
            learning_rate=1e-4,
            init_adapter_dir="/content/lora_main_16",
        )
        stage_out["meta"]["patch_train_s"] = pts
        stage_out["meta"]["patch_count"] = len(train_churn)
        r_patch, s_patch = eval_arm(pm, ptok, "churn_lora_patch", eval_churn, lambda _c: STUDENT_SYSTEM_PROMPT, use_churn_twins=True)
        stage_out["arms"]["churn_lora_patch"] = r_patch
        stage_out["summaries"]["churn_lora_patch"] = s_patch
        del pm, ptok

    elif stage == "churn_recompile":
        # Full sleep-time LoRA recompile: replace old 4 swapped skills with new churn traces and train fresh from scratch!
        churn_set = set(CHURN_SKILL_IDS)
        recompiled_rows = [r for r in train_main if r["skill_id"] not in churn_set] + train_churn
        rm, rtok, rts = train_lora(
            recompiled_rows,
            "/content/lora_churn_recompile",
            num_epochs=epochs,
            lora_r=rank,
            learning_rate=lr,
        )
        stage_out["meta"]["recompile_train_s"] = rts
        stage_out["meta"]["recompile_count"] = len(recompiled_rows)
        r_rec, s_rec = eval_arm(rm, rtok, "churn_lora_recompile", eval_churn, lambda _c: STUDENT_SYSTEM_PROMPT, use_churn_twins=True)
        stage_out["arms"]["churn_lora_recompile"] = r_rec
        stage_out["summaries"]["churn_lora_recompile"] = s_rec
        del rm, rtok

    else:
        raise ValueError(f"Unknown MAIN_STAGE: {stage}")

    gc.collect()
    torch.cuda.empty_cache()

    out_file = data_dir / f"main_{stage}.json"
    out_file.write_text(json.dumps(stage_out, indent=2), encoding="utf-8")
    print(f"\n<<<MAIN_JSON_START:{stage}>>>", flush=True)
    print(json.dumps(stage_out), flush=True)
    print(f"<<<MAIN_JSON_END:{stage}>>>", flush=True)


if __name__ == "__main__":
    main()
