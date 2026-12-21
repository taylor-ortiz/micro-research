# 05 · Parametric skills: compiling ordinal workflows into weights vs. SKILL.md in context

Status: **Complete** (Dec 2026 — 8-skill scaling sweep + 16-skill main study + 4-way skill-churn study on `Qwen/Qwen3-8B`).

## Axiom

> *"Procedural skills—knowing which connector to invoke, in what ordinal order, and how to format the output—can be compiled directly into parametric memory via multi-turn trajectory distillation, eliminating the skill-routing harness and `SKILL.md` prompt tax at inference. The boundary is fluidity: compiled skills work for stable, high-frequency org workflows, and break when a user overrides a rule on the fly, a connector changes underneath them, or a workflow updates faster than you can recompile weights."*

**Research question:** When an agent operates over enterprise connectors and multi-step procedural skills, can **post-trained parametric memory (LoRA via verified multi-turn trajectory distillation)** replace **`SKILL.md` files and `load_skill` harnesses in context**—and where exactly is the **Fluidity Line** (runtime overrides, connector swaps, skill churn) and the **Procedural vs. Episodic boundary**?

---

## Headline Results (16-Skill Main Study, `Qwen/Qwen3-8B` on Colab L4)

Evaluated on a frozen **84-case** main benchmark ([eval_main.jsonl](data/eval_main.jsonl): 48 Core, 6 Multi-Skill Composition, 10 Fluidity Overrides, 12 Near-Miss Negative Controls, 8 Episodic Past-Session Controls) with **zero train/eval entity overlap** and **identical 35-tool JSON schemas** across every arm. Teacher trajectories were generated with MIT-licensed `deepseek/deepseek-v4.1-flash` via OpenRouter (`enforce_distillable_text: true`, 100% deterministically verified, total data cost **\$1.64**).

We report both **Strict All-In Pass Rate** (exact tool sequence, state mutations, AND formatting strings) and **Procedural Tool-Execution Pass Rate** (ignores purely cosmetic prose footers like `"Action taken:"`).

### 1. Core Benchmark (`84` held-out cases)

| Condition | Core Strict (48) | Core Procedural (48) | Composition (6) | Fluidity (10) | Negative Controls (12) | Episodic (8) | Avg Prompt Tok | Avg Turns |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| *Teacher Ceiling (`DeepSeek-V4.1-Flash`, 16 `SKILL.md`)* | *100.0%* | *100.0%* | *100.0%* | *60.0%* | *100.0%* | *100.0%* | — | — |
| `no_skills` (schemas only) | 2.1% | 2.1% | 0.0% | 40.0% | 100.0% | 0.0% | 6,114 | 2.24 |
| `parametric_raw_sft` (LoRA on `SKILL.md` prose) | **0.0%** | **0.0%** | 0.0% | 10.0% | 100.0% | 0.0% | 4,057 | 1.58 |
| `context_skill_harness` (`load_skill` loop) | 6.2% | 6.2% | 0.0% | 50.0% | 100.0% | 75.0% | 11,431 | 3.05 |
| `context_all_skills` (all 16 `SKILL.md` in prompt) | 47.9% | 47.9% | 0.0% *(16.7% proc)* | **90.0%** | 100.0% | 62.5% | 21,590 | 3.25 |
| `context_oracle_skill` (perfect 1-skill router) | 58.3% | 58.3% | 16.7% | 60.0% | 100.0% | **75.0%** | 8,386 | 2.94 |
| **`distill_16` (LoRA on 2,484 traces, 0 `SKILL.md`)** | **79.2%** | **85.4%** | 0.0% | 60.0% | **100.0%** | **0.0%** | **10,233** | 4.05 |
| **`hybrid_16` (compiled LoRA + episodic context)** | 72.9% | 79.2% | **33.3%** | 60.0% | **100.0%** | **75.0%** | 11,056 | 3.57 |

**Key findings from the Core Benchmark:**
1. **Compiled skills beat direct `SKILL.md` injection by +31.3 pts (+37.5 pts procedural) AND beat even a perfect 1-skill oracle router by +20.9 pts** (`79.2%` strict / `85.4%` procedural vs. `58.3%` oracle and `47.9%` all-in-context), while cutting prompt tokens by **52.6%** (`10,233` vs. `21,590`). **12 of 16 skills hit 3/3 (100%) procedural execution.**
2. **Prose SFT fails completely (`0.0%`):** Fine-tuning on raw `SKILL.md` markdown instructions (`parametric_raw_sft`) teaches the model to recite prose (`1.58` avg turns), not execute multi-turn tool chains. Verified trajectory distillation with assistant-only loss masking is what actually compiles procedural memory into weights.
3. **Standard `load_skill` harness collapses at 16 skills (`6.2%`):** On an 8B model, managing both skill discovery (`load_skill`) and multi-step tool execution degrades dramatically compared to direct compilation.
4. **Negative replay (~22%) eliminates over-triggering (`100.0%`):** Mixing 540 abstention/general traces into the 2,484-trace training set kept false-positive skill invocation at **0/12** across every distilled arm.
5. **Clean Procedural vs. Episodic split:** Training the 8 episodic facts in the same LoRA yielded **0.0%** episodic recall in `distill_16`, while keeping episodic facts in context alongside compiled procedural weights (`hybrid_16`) recovered **75.0%** episodic recall (matching the oracle) and boosted multi-skill composition to **33.3%**.
6. **The Fluidity Line is real—specifically for *weight inertia* on safety/ordering overrides:** `context_all_skills` scored **90.0%** (9/10) on live rule overrides vs. **60.0%** (6/10) for `distill_16`. All 4 `distill_16` fluidity failures were classic weight inertia—still calling `request_human_approval` despite explicit CFO/VP Eng emergency overrides (`m_fluid_cfo`, `m_fluid_hotfix_deploy`), starting at `issue_search` when told to start at Notion (`m_fluid_evid_notion`), and approving a medium-risk vendor despite an on-the-fly policy tightening (`m_fluid_ven_med`). Conversely, `distill_16` *passed* live connector deprecation (`notion_create_page` → `docs_create`) and 5 other overrides.
7. **Where 8B weights still struggle:** The remaining procedural misses on `distill_16` clustered on **negative content-redaction constraints** (`public_slack_recap` 0/3—called the right tools in order, but leaked `$` or forbidden numbers in Slack prose) and **exact numeric boundary thresholds** (`$499 vs $500` on `billing_credit`, `>15%` discount deal-desk CC on `external_comms`, `$250` cap on `expense_approval`).

---

### 2. Skill-Churn Study (`24` held-out cases: 4 swapped skills + 12 retained skills)

Four skills (`billing_credit`, `vendor_security`, `meeting_notes_share`, `schedule_reschedule`) had their underlying policies swapped to twin versions. We compared 4 operational strategies on [eval_churn.jsonl](data/eval_churn.jsonl):

| Churn Strategy | Swapped 4 Skills (12) | Retained 12 Skills (12, strict / proc) | Overall Churn (24) | Avg Prompt Tok | Update Time (L4) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `churn_context_edit` (instant `SKILL.md` edit) | 50.0% (6/12) | 50.0% / 50.0% | 50.0% | 25,241 | Instant |
| `churn_lora_stale` (unpatched compiled LoRA) | 33.3% (4/12) | 58.3% / 66.7% | 45.8% *(50.0% proc)* | 9,692 | — |
| `churn_lora_patch` (320-trace patch, zero replay) | **91.7% (11/12)** | 58.3% / 58.3% | 75.0% | 11,431 | ~50 min |
| **`churn_lora_recompile` (full sleep-time recompile)** | **83.3% (10/12)** | **75.0% / 75.0%** | **79.2%** | **9,818** | ~3 hrs |

**Churn takeaways:**
- Leaving compiled weights stale causes swapped skills to drop to **33.3%**.
- A fast **320-trace incremental LoRA patch** (with zero replay of the 12 unchanged skills) flipped the 4 changed skills to **91.7%**—beating instant `SKILL.md` editing (`50.0%`) by **+41.7 pts**—at the cost of mild procedural drift on retained skills (`66.7% → 58.3%`).
- A **full sleep-time LoRA recompile** (12 retained + 4 updated skills, 2,324 traces) eliminated forgetting entirely (**75.0%** on retained skills, **83.3%** on swapped, **79.2%** overall—**+29.2 pts** over instant `SKILL.md` editing while using **61% fewer prompt tokens**).

---

### 3. Sample-Efficiency Scaling Sweep (8-Skill Pilot, `46` held-out cases)

Before running the 16-skill main study, we swept training trajectories per skill (`18 → 40 → 80`, with ~24% negative replay) on 8 skills to find the data knee:

| Arm (`Qwen3-8B` L4) | Traces / Skill | Core Strict (25) | Fluidity (6) | Negative (8) | Episodic (4) | Avg Prompt Tok |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `no_skills` | — | 8.0% | 66.7% | 87.5% | 0.0% | 4,254 |
| `context_all_skills` (8 `SKILL.md`) | — | 44.0% | 66.7% | 100.0% | 75.0% | 13,044 |
| `context_oracle_skill` (1-skill router) | — | 68.0% | 66.7% | 87.5% | 100.0% | 6,647 |
| `distill_18` | 18 | 24.0% | 83.3% | 100.0% | 0.0% | 7,195 |
| `distill_40` | 40 | 40.0% | 66.7% | 100.0% | 0.0% | 7,416 |
| **`distill_80`** | **80** | **68.0%** | **100.0%** | **100.0%** | **0.0%** | **7,476** |
| `hybrid_80` (LoRA + episodic ctx) | 80 | 60.0% | 83.3% | 100.0% | 100.0% | 6,980 |

At 80 trajectories/skill, compiled LoRA tied the perfect 1-skill oracle (`68.0%`). Scaling to **120 trajectories/skill** in the 16-skill main study pushed strict core accuracy to **79.2%** (**85.4%** procedural).

---

## Pre-Registered Credence Verdicts

| Pre-Registered Prediction | Credence | Outcome |
| :--- | :---: | :--- |
| Trajectory distillation beats raw `SKILL.md` prose SFT by ≥ 35 pts | 75% | **Confirmed (+79.2 pts strict / +85.4 pts proc):** `79.2%` vs. `0.0%`. |
| Distilled LoRA matches or beats `context_all_skills` and `context_skill_harness` while cutting prompt tokens | 65% | **Strongly confirmed:** `79.2%` vs. `47.9%` (`context_all_skills`) and `6.2%` (`load_skill`), with **52.6% fewer prompt tokens** (`10,233` vs. `21,590`). Even beat the `58.3%` perfect oracle router by +20.9 pts. |
| Compiled skills suffer measurable **weight inertia** on runtime overrides vs. context skills | 70% | **Confirmed:** `distill_16` `60.0%` vs. `context_all_skills` `90.0%` (-30 pts); all 4 failures were explicit weight-inertia overrides. |
| Parametric recall of episodic past-session memories lags selective context by ≥ 25 pts | 75% | **Confirmed (-75 pts):** `distill_16` `0.0%` vs. `hybrid_16` / `context_oracle_skill` `75.0%`. |
| On skill churn (25% swapped), incremental LoRA patch shows incomplete flipping or forgetting vs. full recompile or instant `SKILL.md` edit | 65% | **Partially confirmed (with a surprise):** Incremental patch flipped swapped skills to **91.7%** (beating `context_edit`'s `50.0%`), but did show procedural forgetting on retained skills (`66.7% → 58.3%`), which full sleep-time recompile eliminated (`75.0%` retained, `79.2%` overall). |

---

## Economics & KV-Cache Break-Even Math

`distill_16` saves **`11,357` prompt tokens per task** vs. `context_all_skills` (`21,590 → 10,233`, `-52.6%`).
- **One-time compile cost (16 skills × 120 traces):** `\$1.64` OpenRouter teacher generation + ~3.8 hrs on Colab L4 (~`\$3.50` equivalent GPU compute) ≈ **`\$5.14` total**.
- **At `\$0.10 / 1M` hosted 8B input tokens:**
  - **Uncached:** breaks even in **~4,526 tasks**.
  - **With 90% KV prefix cache discount on the extra `SKILL.md` prompt:** breaks even in **~45,258 tasks**.
- **At `\$0.20 / 1M` input tokens:** **~2,263 tasks** uncached / **~22,629 tasks** with 90% KV caching.

In practice, on an 8B model, **accuracy—not just token savings—is the main reason to compile**: `distill_16` delivers a **+31.3 pt accuracy jump** over `context_all_skills` (and **+20.9 pts** over a perfect router) that KV caching cannot buy.

---

## Key Implementation Detail: Qwen3 `<think>` Train/Eval Mask Parity

When fine-tuning `Qwen/Qwen3-8B` with `enable_thinking=False`, Qwen3's chat template appends `<|im_start|>assistant\n<think>\n\n</think>\n\n` at inference Turn 1, whereas its training template omits empty `<think>` blocks on intermediate tool-calling turns. Without normalizing every assistant turn to include `<think>\n\n</think>\n\n` and setting `response_part="<|im_start|>assistant\n<think>\n\n</think>\n\n"` in `train_on_responses_only`, early pilot runs collapsed to `4.0%`. Normalizing assistant turns and asserting `"<tool_call>" in masked_preview` before training fixed this permanently.

---

## Honest Limitations & Confounds

1. **Teacher-to-student capability transfer:** The 16-skill main study distilled from `DeepSeek-V4.1-Flash` (`100%` core ceiling) into `Qwen3-8B`, so part of the gain over `context_oracle_skill` (`58.3% → 79.2%`) reflects teacher-policy transfer in addition to context-to-weight compilation. A pure `Qwen3-8B` self-distillation control (`parametric_self_distill`) was not run in the 16-skill main pass.
2. **Simulated stateful workspace:** All 35 connectors are deterministic local Python state machines, not live external SaaS APIs with flaky network latency or unstructured messy payloads.
3. **Single student model & quantization:** Tested on `Qwen/Qwen3-8B` (4-bit QLoRA with Unsloth int8 base promotion on L4 24 GB). Larger frontier students (32B–70B+) would score higher on `context_all_skills`, narrowing the accuracy gap while keeping the token, latency, and Fluidity Line tradeoffs intact.
4. **Multi-skill composition remains weak (`0%` `distill_16`, `33.3%` `hybrid_16`):** Training only single-skill trajectories did not spontaneously generalize to chaining two skills in one request; compositional trajectory augmentation is needed if multi-skill chaining is required.

---

## 16-Skill Catalog & Frozen Test Suites

All 16 skill definitions live in [main/skills_16.py](main/skills_16.py), and every shared evaluation prompt across all arms is frozen in [data/eval_main.jsonl](data/eval_main.jsonl) (84 cases) and [data/eval_churn.jsonl](data/eval_churn.jsonl) (24 cases).

| # | Skill ID | Domain | Core Mechanism | Churn Swap? |
|---:|---|---|---|:---:|
| 1 | `customer_escalation` | GTM / Account Ops | Causal chain + P0/ticket-count branching | |
| 2 | `external_comms` | GTM / Account Ops | Internal vs. external approval gate + >15% deal-desk CC | |
| 3 | `public_slack_recap` | GTM / Account Ops | Strict `$`/email redaction + Slack formatting | |
| 4 | `renewal_risk_check` | GTM / Account Ops | Usage/health branching + CRM note / alert | |
| 5 | `billing_credit` | Finance / Billing Ops | `$500` spend gate + legal-hold Finance VP approval | Yes |
| 6 | `expense_approval` | Finance / Billing Ops | Expense cap + receipt check + manager gate | |
| 7 | `invoice_dispute` | Finance / Billing Ops | Discrepancy threshold branching + dispute + autopay hold | |
| 8 | `po_verification` | Finance / Billing Ops | Epistemic restraint when PO is missing | |
| 9 | `bug_triage` | Engineering / Security | Log/error-rate branching + labeling + PagerDuty | |
| 10 | `deploy_freeze_gate` | Engineering / Security | Deploy freeze check + Engineering VP approval gate | |
| 11 | `vendor_security` | Engineering / Security | Risk-tier security ticket + approval routing | Yes |
| 12 | `moving_target_hunt` | Engineering / Security | Multi-hop cross-system search with stale dead ends | |
| 13 | `meeting_notes_share` | Team Admin | Causal URL handoff (Notion → Slack) | Yes |
| 14 | `schedule_reschedule` | Team Admin | Epistemic restraint on ambiguous calendar matches | Yes |
| 15 | `travel_booking` | Team Admin | `503` portal error recovery + fallback alert | |
| 16 | `audit_evidence_hunt` | Team Admin | Multi-hop SOC2 evidence hunt with dead ends | |

---

## Repository Layout & Saved Data

- `main/` — 16-skill definitions (`skills_16.py`), 35-connector stateful workspace (`workspace_16.py`), dual-metric grader (`grader_16.py`), frozen eval generator (`eval_main.py`), OpenRouter trajectory generator (`generate_main.py`).
- `colab/` — Staged Colab L4 runner (`run_main_study.py`) and stage configs (`main_stage_*.py`).
- `data/` — Frozen eval sets (`eval_main.jsonl`, `eval_churn.jsonl`), verified datasets (`train_main_16x120.jsonl`, `train_churn_swapped.jsonl`, `train_main_raw_sft.jsonl`), teacher eval (`teacher_main_eval.json`), and all saved stage outputs (`main_context_base.json`, `main_raw_sft.json`, `main_distill_main.json`, `main_churn_eval.json`, `main_churn_recompile.json`, `main_study_summary.json`, plus pilot sweep `sweep_*.json`).
- `build/` — Original 8-skill pilot and scaling sweep code.

## Reproduction

```bash
cd 05-parametric-skills
cp .env.example .env
# Add OPENROUTER_API_KEY to .env
uv run python main/eval_main.py
uv run python main/generate_main.py --live --concurrency 12
```
