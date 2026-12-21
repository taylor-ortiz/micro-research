# Can a SKILL.md Live in Model Weights Instead?

*Most agents read `SKILL.md` manuals out of the prompt on every turn. I fine-tuned 16 enterprise skills straight into a free local 8B model's weights using verified multi-turn trajectories, deleted every `SKILL.md` file from the prompt, and mapped out where weights win and where context still has to take over.*

![Can a SKILL.md Live in Model Weights Instead?](hero.jpg)

## Why I looked at this

If you have read my recent research, you'll know that I am really into memory right now. A lot of our solutions at Ping are graduating to a level of sophistication that requires continual context injection in the form of semantic, episodic, or procedural memory. That is what allows an agent to know a user better than it ever has before and heavily influences reasoning and decision making. This personalized influence, I believe, is one of the core AI engineering fundamentals that will truly end up being the defining moment for enterprises looking to get value from this technology.

My research to date has been squarely about creative and efficient ways to store and retrieve the right context at test time (when a user interacts with an agent) or sleep time (looking at historical trajectories and creating memory context). In this post, I turn my focus to exploring parametric memory, looking at ways we can supplement the actual model weights with memory to understand how it influences model reasoning and action, while evaluating accuracy and token cost.

Specifically, I wanted to test which types of memory actually do best in parametric memory versus context memory. That led to a simple axiom: "Procedural skills (knowing which tools to call, in what order, and under what rules) can be stored directly in model weights, removing the need to stuff `SKILL.md` manuals into the prompt or run a skill-routing harness. There is a real gap between handing a model a markdown file to interpret at inference time and training its weights on verified multi-turn trajectories that demonstrate the exact connectors, steering, and step sequences you want. A model shaped by those multi-turn signals will significantly outpace a model trying to connect those dots on the fly from a static instruction file."

## What the heck is parametric memory?

Broadly speaking, agent memory lives in one of two places. The first is context memory (non-parametric), which is everything we inject into the prompt at runtime: chat history, RAG results, retrieved notes, or `SKILL.md` files. You can think of context memory like sticky notes on your monitor or an open binder on your desk. It is easy to update in five seconds, lives outside the model (captured in a database or file and retrieved back into the prompt when needed), and still occupies your prompt window on every turn (even when KV prefix caching cuts the cost of re-reading it).

Parametric memory is the opposite. It is knowledge baked directly into the model's actual weights during training or fine-tuning, closer to muscle memory than a reference sheet. You do not have to rebuild a model from scratch to do this, either. With a lightweight adapter called a LoRA (which only touches about 1% of the model's parameters), you can train repeatable behaviors onto an open-weight model like `Qwen3-8B` and hot-swap or update it overnight. Right now, most agent builders treat every type of memory (one-off episodic facts and repeatable procedural workflows alike) as context memory. In this study, I wanted to see what happens when we move procedural skills into parametric memory instead, training the LoRA on verified multi-turn trajectories (full, step-by-step chat transcripts of an agent successfully running a skill from start to finish, including every tool call and result).

## What I found

Supervised fine-tuning worked really well for procedural skills and poorly for episodic memory. I took 16 enterprise skills and generated 120 verified multi-turn trajectories for each one, showing the exact tool call sequences, branching, safety gates, and payloads. I combined those with normal non-skill chats (so the model wouldn't over-trigger) and episodic past-session examples to fine-tune `Qwen3-8B` using LoRA, then evaluated it on 48 separate test scenarios (3 per skill).

- **85% tool execution with no `SKILL.md` in the prompt** (79% when also requiring final-reply formatting labels), using **53% fewer prompt tokens** and **0 false triggers** on look-alike questions.
- **48% with all 16 `SKILL.md` files stuffed into context** on the exact same untuned `Qwen3-8B` (and only **6%** when letting it look up and load skills on demand).
- **58% even on an oracle test** where untuned `Qwen3-8B` was handed only the single exact skill it needed.
- **0% when fine-tuning directly on raw `SKILL.md` markdown text**, confirming that verified multi-turn trajectories are what actually drive the gain.
- **0% on episodic past-session facts from weights alone**, snapping back to **75%** once those facts were kept in context alongside the LoRA.

## What I expected

I had watched some previous lectures from Stanford professors indicating that parametric memory is sometimes better for procedural tasks, but I didn't quite know what that meant. In the beginning of this journey to understand memory more, I sort of looked at procedural memory as strictly traces of tool calling that were logged for reuse based on the successful outcome of that agent routing. An example would be if our agent determined that a sequence of tasks was necessary and I concluded somehow that it was an adequate workflow for that task, then I could load that into memory and make tool routing more deterministic for certain types of tasks by learning from the past. As I reflected more on that concept, I started to think about skills in everyday use and how parametric memory might hold and run those rules directly in its weights.

Going into the test, I expected weights trained on verified multi-turn traces to beat static `SKILL.md` prompts on repeatable workflows, while falling flat on one-off episodic facts. At the same time, I wasn't sure multi-step tool order would hold up without making the model trigger-happy on normal questions, and I expected prompt-based `SKILL.md` files to stay ahead whenever a user bent a rule on the fly or when company policies changed.

## How I tested it

To make this feel close to real enterprise agent work, I built a local Python sandbox with 35 stateful mock connectors (CRM, billing, support tickets, PagerDuty, Slack, Notion, email, calendar, deploy pipelines, and similar tools). When the model calls a tool, the sandbox actually returns live state, updates records, queues human approvals, or throws realistic errors like a 503 outage.

Across those tools, I wrote 16 enterprise skills spanning four areas (GTM and Account Ops, Finance and Billing, Engineering and Security, and Team Admin). The skills covered the kinds of multi-step procedural rules real teams deal with every day:

* Strict step ordering and branching (checking support tickets before paging on-call on a P0 outage)
* Spend and safety gates (auto-approving billing credits under $500, while stopping to ask the Finance VP for anything higher or on legal hold)
* Audience and privacy guardrails (drafting external emails for approval and redacting dollar figures from public Slack recaps)
* Error recovery and restraint (falling back cleanly when a portal returns a 503 error, or stopping to ask a human when a calendar request is ambiguous)
* Multi-hop cross-system search (tracking down a "moving target" deployment token across CRM, billing, Notion, and Slack even when some systems have stale dead ends)

To build the training set, I used an MIT-licensed open-weight teacher model (`DeepSeek-V4.1-Flash` via OpenRouter, with distillable text enforced) to run each of the 16 skills 120 times across diverse synthetic prompts. (To pick that number, I first ran an 8-skill pilot scaling sweep at 18, 40, and 80 trajectories per skill: accuracy climbed steadily from 24% to 40% to 68%, tying the 1-skill oracle at 80, so I bumped the main run to 120 per skill for coverage.) Every single trajectory had to pass a strict Python verifier checking tool order, branching, and payloads before it was allowed into the training data. While the teacher model read the `SKILL.md` file to generate each run, I stripped every `SKILL.md` instruction out of the system prompt before training `Qwen3-8B`, leaving only a bare generic system line and the 35 tool schemas so the model had to absorb the rules into its weights. I also mixed in 540 normal non-skill chats (about 22% of the set, so the model would not fire tools on unrelated questions) plus 24 episodic past-session examples, totaling 2,484 verified trajectories for $1.64 in API cost. From there, I fine-tuned `Qwen/Qwen3-8B` (Apache 2.0) with a LoRA on a single Google Colab L4 GPU (about 4 hours), training the weights only on the assistant's tool calls and replies.

To avoid any train/test bias, I kept the training and test prompts completely separate. Every training run used its own pool of synthetic companies, services, vendors, and phrasings, screened automatically to ensure zero overlap with the evaluation set. I then evaluated every setup on the exact same frozen set of 84 brand-new scenarios: 48 core skill tests (3 unique cases per skill), 12 look-alike negative questions where the agent should answer normally and call zero tools, 10 live one-off overrides (where the user explicitly tells the agent to break a standard rule just this once, such as skipping VP approval because the CFO already signed off, bypassing a deploy freeze for an emergency hotfix, or starting a search in Notion instead of the issue tracker), 8 episodic past-session fact checks, and 6 prompts requiring two skills back-to-back. I also ran a separate 24-case policy-change test where 4 of the 16 skills had their rules swapped while the other 12 stayed the same. All 16 skill definitions and every exact test prompt live in the repo ([skills_16.py](https://github.com/taylor-ortiz/micro-research/blob/main/05-parametric-skills/main/skills_16.py), [eval_main.jsonl](https://github.com/taylor-ortiz/micro-research/blob/main/05-parametric-skills/data/eval_main.jsonl), and [eval_churn.jsonl](https://github.com/taylor-ortiz/micro-research/blob/main/05-parametric-skills/data/eval_churn.jsonl)).

Every setup competed on the exact same `Qwen3-8B` model with the exact same 35 tool schemas in the prompt. On the untuned base model, I tested no skills, on-demand skill loading, all 16 `SKILL.md` files stuffed into context, and an oracle setup where I handed it only the single right skill for each question. On the fine-tuned side, I tested a LoRA trained directly on raw `SKILL.md` markdown text, our trajectory-trained LoRA with zero `SKILL.md` in context, and a hybrid setup that paired the trained LoRA with episodic facts kept in context. Every run was graded deterministically in Python against the actual tool trace and workspace mutations, with no LLM judge involved.

![How I built the LoRA and tested all 7 setups](images/how-tested.png)

## A closer look at what happened

### Reading a `SKILL.md` file vs. muscle memory

The clearest way to see the gap between a model reading a `SKILL.md` file and running from trained weights is to look at the actual tool traces. Figure 2 shows four real runs from `Qwen3-8B` on unseen test scenarios. On the deploy freeze check, stock `Qwen3-8B` with all 16 `SKILL.md` files in context checked deploy status, saw an active freeze, and still pushed to production anyway. Even when handed only the single deploy-freeze manual, it stopped without requesting Engineering VP approval. Our trajectory-trained LoRA, with zero `SKILL.md` text in the prompt, checked status, saw the freeze, requested Engineering VP approval, and held the deploy. On invoice disputes and the multi-hop "moving target" hunt (chasing clues across CRM, billing, a Notion dead end, and Slack), the LoRA chained four tools cleanly in order and went 3 for 3.

![Four real runs: reading a manual vs. muscle memory](images/real-runs.png)

### Accuracy, tokens, and why raw docs scored 0%

Across all 48 core workflow tests, the trajectory-trained LoRA led every `Qwen3-8B` setup at 85% tool execution (79% when also requiring exact final-reply formatting labels), going 3 for 3 on 12 of the 16 skills while cutting prompt tokens by 53% (10.2k vs. 21.6k) and firing 0 false triggers across 12 look-alike negative questions. On paired tests, it beat stuffing all 16 `SKILL.md` files into context on 18 cases with 0 regressions (p < 0.00001), and beat the 1-skill oracle on 16 cases vs. 3 (p = 0.004). Meanwhile, the LoRA trained directly on raw `SKILL.md` markdown text scored 0 out of 48 (averaging 1.6 turns), confirming that static written rules in weights teach a model to talk about policies instead of executing tool calls. That also highlights an important operational detail: because multi-turn traces shape model habits so strongly, you have to validate trajectories before training so sloppy workarounds never get baked into weights.

![Trajectory LoRA hit 85% with zero SKILL.md on Qwen3-8B](images/accuracy-vs-tokens.png)

### Where weights hit a wall (and context takes over)

The test also showed cleanly where weights fall short and where context still wins. On the 8 episodic past-session facts, weights alone scored 0%, and keeping those facts in context alongside the LoRA (Hybrid) brought recall right back to 75%. On the 10 live one-off overrides (like the fourth card in Figure 2, where the user explicitly tells the agent that the CFO already pre-approved an $800 credit), prompt-based `SKILL.md` listened 90% of the time, while the trained LoRA stuck to its approval habit and only obeyed 60% of the time. Even inside the 48 core tests, the few remaining 8B misses clustered around strict negative redaction rules (leaking dollar figures in public Slack recaps, 0/3), tight numeric boundary checks ($499 vs. $500), and chaining two skills back-to-back without multi-skill training examples (0% on the LoRA alone, 33% on Hybrid).

![Where context still wins, and what happens when rules change](images/context-vs-churn.png)

### What happens when rules change?

The biggest objection to fine-tuning is that company rules change. To test that, I swapped the policies on 4 of the 16 skills while leaving the other 12 untouched (right side of Figure 4). Leaving the old LoRA alone predictably broke on the changed skills (33%), editing `SKILL.md` in context only hit 50% overall on `Qwen3-8B`, and retraining the LoRA overnight reached 79% overall without forgetting the other 12 skills.

### Why bother if frontier models already hit 100%?

Our frontier teacher (`DeepSeek-V4.1-Flash`) scored 100% on the 48 core tests with all 16 `SKILL.md` files in context, so big paid models can already read skill files just fine. The case for baking skills into weights is cost and ownership at scale: running 100,000 tasks with 16 skills in context costs roughly $7,000 uncached on a Sonnet-class model (about $1,770 even with 90% KV caching), whereas generating the training traces cost $1.64 once and running `Qwen3-8B` locally costs $0 per call forever. Of course, 85% and 100% are not an equal reliability swap yet: in enterprise ops, one leaked revenue figure in public Slack costs far more than $1,770 in API tokens, so a compiled 8B model only makes sense once that gap closes (or when paired with deterministic guardrails in code).

## What I'd do with this

Honestly? Probably nothing right now. The biggest unknown for me is which way the pendulum will swing on token affordability in the future. Right now, the norm for most business users is to write a skill and then run that skill, injecting it into the context window on every run. Now, KV cache does do a lot of heavy lifting, because there is a shared benefit to creating a reusable workflow and keeping your cache hit rate as high as possible. However, if procedural memories stay relatively constant and do not change, especially as we mature our transformation activities around AI native tooling that reinvents the way most people work, would an approach like this be suitable in how we route certain inference to open weight models whose weights are fine-tuned on procedural memory that is specific for their business domain? It seems plausible that this is a way you could grow and compound a personalized and free model over time to understand your business and the workflows it depends on, without any upkeep of skills.

## What I can't claim yet

A few honest limits and confounds in this run:

* **Teacher distillation and a missing "distilled skill-reader" control:** Generating the 2,484 training traces with `DeepSeek-V4.1-Flash` (100% core accuracy) means part of the jump from 58% to 85% comes from distilling a stronger teacher. I did not test fine-tuning `Qwen3-8B` on those exact same traces while keeping `SKILL.md` in context, which would cleanly separate "weights beat prompts" from "distillation improved `Qwen3-8B`'s tool calling."
* **Hard guardrails belong in code, not weights:** The 8B LoRA's riskiest misses (redacting dollar amounts in Slack and $499 vs. $500 spend thresholds) are strict compliance checks that belong in deterministic middleware or tool code, leaving weights to handle fuzzy intent routing and multi-step orchestration.
* **Tool schemas still take half the prompt:** Even with zero `SKILL.md` text, 35 tool schemas across ~4 turns still used 10.2k prompt tokens. With 90% KV prefix caching on cloud APIs, local privacy, zero API spend, and making small models reliable matter more than raw token savings alone.
* **Small override sample and weak two-skill chaining:** The 90% vs. 60% drop on one-off overrides (9/10 vs. 6/10, p = 0.375) showed clear habit stubbornness in the traces, though 10 cases is too small for statistical significance, and pure imitation training (SFT) on single skills did not generalize to chaining two skills back-to-back (0% LoRA alone, 33% Hybrid).
* **Simulated workspace and single 8B student:** All 35 connectors were deterministic Python mocks, and every run used `Qwen3-8B` (QLoRA on Colab L4). Frontier models already read 16 `SKILL.md` files at near-100%, and larger open models (32B to 70B) could narrow the gap.

**What I want to test next:**

* Running both a pure self-distillation control (`Qwen3-8B` generating its own verified traces) and a "distilled skill-reader" control (training on the same DeepSeek traces while keeping `SKILL.md` in context).
* Running a lightweight reinforcement learning pass (such as GRPO) against our existing Python verifier on overrides, redaction, and two-skill combos to fix SFT rigidity.
* Testing a routing layer that sends stable domain workflows to a local fine-tuned 8B model while escalating ambiguous or fluid requests to a frontier model.

Full research brief, code, and raw run data: [05-parametric-skills on GitHub](https://github.com/taylor-ortiz/micro-research/tree/main/05-parametric-skills).
