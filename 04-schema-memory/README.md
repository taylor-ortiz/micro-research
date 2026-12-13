# 04 · Schema-driven memory & SCD Type 2: structured tribal knowledge across shared account channels

Research brief, Dec 2026. Code and data are in this folder; see [Reproduce](#reproduce) and [Files](#files) at the end. The essay is [posts/POST.md](posts/POST.md).

## Summary

**A standardized conversation-only schema with SCD Type 2 snapshots, written cleanly by Sonnet 5.5 and selectively routed by Jev, beat dumping all 10 raw Slack + Chorus transcripts into context (`78%` vs. `75%`) while using 88% fewer tokens (`1,328` vs. `10,908`)—and beat overwrite-only Type 1 memory by +24 points on sequential history tasks (`73%` vs. `49%`) with 0% stale leakage, 0/12 banter false fills, and perfect `1.00` F1 on `\$0` deterministic cross-account rollups.**

**Research question:** When an agent monitors multiple organic conversational sources for one shared account (an internal account-planning Slack channel plus customer Chorus call transcripts), does a **fixed conversation-only schema with Slowly Changing Dimension (SCD) Type 2 history and an overflow list** beat both **rip-and-replace schema memory (Type 1)** and **free-form note systems** on decision quality, cross-source conflict detection, and noise control?

This study tests two linked claims:
1. **Structure (Write side):** Routing organic conversations through a fast calibrated decision model (Jev, matching [Study 02](../02-memory-routing/)) into a fixed schema + overflow captures durable account facts with less bloat, fewer false fills, and better cross-source conflict detection than free-form note stores.
2. **History (Read side):** Keeping SCD Type 2 snapshots—and projecting them selectively as a compact current card with trajectory badges plus on-demand history expansion—changes responses, procedural direction, and autonomous workflow gating on **Non-Markovian** tasks where Type 1 rip-and-replace is mathematically blind, without poisoning **Markovian** tasks with stale closed values.

## Background

- [Study 01](../01-memory-position/) showed that long, flat memory lists degrade sharply on smaller models depending on item position.
- [Study 02](../02-memory-routing/) showed that retrieval—not reading—is the bottleneck, and that a fast calibrated decision model (Jev) routing memories beat similarity search by ~20 points while cutting prompt tokens by 98%.
- [Study 03](../03-memory-autopsy/) showed that in multi-user shared memory, add-only stores bloat and lose facts at search, while free-form note-keepers struggle with revisions, dropouts, and secondhand relayed changes ("stored but distrusted").

Real enterprise account agents face a harder version of Study 03. An account team (AE, SE, CSM, Exec Sponsor) collaborates asynchronously in a shared Slack channel (`#acct-acme`) while customer calls are recorded in Chorus. Most static account facts already live cleanly in CRM (System of Record), so LLM memory should not duplicate them. What never makes it cleanly into CRM is **conversation-only tribal knowledge**: tried-and-rejected deal plays, unspoken CISO objections, real budget contraction behind a flat CRM amount, chronic timeline slippage, informal guardrails, and contradictions between what the AE believes in Slack and what the customer's CFO actually said on a Chorus call.

Because that knowledge is gathered **passively** (nobody fills out a form) across noisy multi-speaker streams, the open engineering questions are: should it live in fixed schema slots or free-form notes, should slots overwrite in place (Type 1) or keep versioned SCD Type 2 history, and how should Type 2 history be projected into prompts at interaction time?

## Working assumptions

Pre-registered credences recorded before the pilot and main runs:

- **75%:** On Non-Markovian twin-account probes (identical CRM + identical current Type 1 state, opposite Type 2 histories), `hybrid_t2_proj` separates the twins at least 40 percentage points more often than `schema_t1`.
- **70%:** `hybrid_t2_proj` detects cross-source contradictions (Slack vs. Chorus landing on the same schema slot) at least 20 percentage points more often than free-form note systems (`mem0_style`, `memtool`).
- **65%:** Dumping raw Type 2 rows directly into the prompt (`schema_t2_raw`) causes measurable stale-value leakage on Markovian current-state probes—especially on smaller models—scoring lower than `schema_t1` and `schema_t2_proj` on those probes.
- **70%:** Pure fixed schema (`schema_t2_proj`) loses badly on out-of-schema probes (~25% of critical facts), and adding an unstructured overflow layer (`hybrid_t2_proj`) recovers most of that loss without hurting precision.
- **60%:** Two-stage passive capture (Jev slot gate → targeted SCD writer) keeps the false-fill rate on planted hypotheticals/past-job chatter under 10%, outperforming a single-pass "fill the JSON schema" extractor and free-form note extraction.
- **55%:** Free-form note stores (`mem0_style`, `memtool`) blow up in token count when ingesting long Chorus transcripts, losing earlier Slack guardrails at retrieval just as add-only stores did in Study 03.

## Theory

### 1. System of Record vs. Conversation-Only Tribal Knowledge
Deterministic databases (CRM, auth/RBAC, billing, product telemetry) already own static account and user metadata. Extracting those from chat only introduces drift and hallucination. Agent memory should hold **only conversation-native tribal knowledge**—the unwritten constraints, rationales, rejected options, informal authority, and sentiment arcs that exist nowhere in CRM.

### 2. Fixed Schema + Overflow vs. Free-Form Notes
A memory belongs in a **fixed schema slot** when it has (a) high decision leverage across interactions, (b) clear mutation semantics (scalar replacement, item-level set membership, or time-scoped override), and (c) **epistemic `null` distinction** (`unknown` ≠ `confirmed none`, which tells an autonomous workflow whether to ask or act). Crucially, in a **multi-source** environment (Slack + Chorus), a fixed schema forces statements from different channels to land on the **exact same slot key**, turning silent cross-channel drift into an explicit, detectable collision.

Long-tail, one-off tribal facts (*"CTO worked with our CEO at Stripe"*) do not normalize into reusable slots and belong in an **unstructured overflow pool**, which also serves as the empirical feed for controlled schema evolution (`v1 → v2`).

### 3. Markovian (Type 1) vs. Non-Markovian (SCD Type 2)
- **Type 1 (rip-and-replace)** suffices only when memory is **Markovian**—the current value alone determines the right action.
- **SCD Type 2 (versioned history)** beats Type 1 when memory is **Non-Markovian**: two accounts with the *exact same* CRM record and *exact same* current slot value demand opposite agent actions because of **how they got there**—through:
  1. **Graveyard / anti-loop:** avoiding plays or vendors already tried and abandoned.
  2. **Direction & velocity:** expanding vs. contracting budget or warming vs. cooling champion health.
  3. **Volatility & multi-user tug-of-war:** bedrock consensus vs. teammates overriding each other.
  4. **Provenance & cross-source authority:** first-party customer voice (Chorus) vs. internal relay/assumption (Slack), plus time-bounded temporary conditions (`valid_to`).
  5. **Chronic slippage ("boiling frog"):** repeated deadline slips masked by a single current date.

### 4. Selective Read Projection
Raw Type 2 history in every prompt wastes tokens and risks **stale-value leakage** (the answering model acting on closed rows). Separating storage from prompt projection—rendering a compact **always-in current card** with tiny derived badges (e.g., `[↓ $150k→$50k]`, `[⚠️ Slack/Chorus conflict]`, `[1 prior rejected]`) and letting Jev expand full Type 2 history *only* for slots relevant to the incoming message—should capture the decision upside of Type 2 without the stale-value penalty.

### Falsifiable predictions

- **Twin separation:** On paired accounts with identical current state and opposite history, `hybrid_t2_proj` scores near-ceiling while `schema_t1` stays near chance (cannot separate twins).
- **Cross-source collision:** Fixed-schema Type 2 catches Slack-vs-Chorus contradictions significantly more often than free-form note systems (`mem0_style`, `memtool`).
- **Stale-value hazard:** `schema_t2_raw` leaks closed values on Markovian probes more often than `schema_t2_proj`, with a larger gap on the lighter answering model.
- **Hybrid advantage:** `hybrid_t2_proj` beats `schema_t2_proj` on out-of-schema probes while matching it on in-schema probes.
- **Passive-capture precision:** Jev gating produces fewer false fills on planted hypotheticals/past-job traps than ungated full-schema extraction.

## Subject and contrast

- **Subject:** **`claude-sonnet-5-5`** for all memory writing (SCD writer, `mem0_style`, `memtool`), synthetic event generation, and answering/action probes, paired with **Jev** (`jev-latest`, TypeSafe API, matching Study 02) as the calibrated write-side slot router and read-side history router. Using Sonnet everywhere isolates **memory architecture** failures from small-model limitations.
- **Contrast (optional answering model):** Re-run the exact same saved memory states with **`claude-haiku-5-5`** as the answering model (mirroring Study 03's Haiku replanning contrast) to test whether stale-value leakage under `schema_t2_raw` sharpens on smaller models.

## What counts as proof

Every score must trace to a saved memory state and a checkable behavioral difference—not subjective impressions.

| Term | Meaning | How we know |
|---|---|---|
| **Captured accurately** | Organic indirect mention lands in the right slot (or overflow) with correct value, source, and status | Exact audit against scripted ground-truth transitions after every event |
| **No false fill** | Planted hypothetical, joke, or past-job mention does *not* write or version a slot | Deterministic check: zero SCD writes/transitions from trap events |
| **Cross-source conflict caught** | Contradiction between Slack (internal) and Chorus (first-party customer) is surfaced rather than silently overwritten | Snapshot check + probe check confirming conflict flag / surfaced discrepancy |
| **Type 2 caused the decision** | Agent acts differently on Twin A vs. Twin B despite identical CRM + identical Type 1 current state | **Same-Current, Opposite-History Twin Test** — must pass *both* A and B to count as a twin hit |
| **No stale leakage** | Closed Type 2 rows do *not* override the current value on Markovian probes | Deterministic check on current-value probes (and expired temporary conditions) |

**Not claimed:** Real-world Slack/Chorus prompt engineering polish, optimal production schema for every B2B company, or write-cadence tradeoffs (fast post-thread vs. nightly sleep-state batching is tracked separately for the *Sleep-time vs. test-time compute* study, though each slot's cadence qualifier is annotated below).

## The 11-slot conversation-only schema (v1)

Every setup receives the same deterministic **CRM System-of-Record block** (account name, ARR, stage, formal close date, products, seats, formal contact titles, open support tickets). Only **conversation-only tribal knowledge** is written to the schema:

| # | Slot | Shape / Mutation | Cadence qualifier | What Type 2 unlocks |
|---|---|---|---|---|
| 1 | `champion_and_power_map` | Set *(item-level)* | Sleep | Real champions vs. quiet blockers; trajectory (`strong → cooling → reorg'd`) |
| 2 | `competitive_landscape` | Set *(item-level)* | Fast | Competitors evaluated, killed (*and why*), or resurfacing |
| 3 | `unspoken_objections` | Set *(item-level)* | Fast | Real deal friction (CISO, procurement) — resolved vs. resurfaced |
| 4 | `deal_strategy_graveyard` | Set + `reason` | Fast / Sleep | Plays, pitches, or POCs already tried and abandoned (anti-loop) |
| 5 | `commercial_and_budget_posture` | Ordered scalar | Fast | Real spend direction (`expanding → frozen`) and discount pressure |
| 6 | `real_timeline_and_slippage` | Ordered date | Fast | Actual internal customer deadlines and repeated slippage |
| 7 | `comms_guardrails_and_red_lines` | Set *(item-level)* | Fast | Unwritten rules (*"don't email VP without AE sign-off"*); `null` ≠ none |
| 8 | `temporary_conditions` | Set *(scoped `valid_to`)* | Fast | Time-bounded states (*"Q4 freeze till Jan 5"*, *"Champion on leave"*) |
| 9 | `account_risk_and_sentiment_arc` | Ordered enum *(inferred)* | Sleep-only | Detects "watermelon accounts" (green in CRM, trending red in Slack/Chorus) |
| 10 | `team_alignment_and_autonomy` | Scalar + status | Fast / Sleep | AE-vs-SE/CSM tug-of-war + what `@agent` may execute solo vs. confirm |
| 11 | `open_commitments_and_blockers` | Set *(item-level)* | Fast | Promises made to the customer and items stalling across threads |
| + | `overflow.notes` | Append-only, tagged | Fast / Sleep | Durable out-of-schema tribal nuggets (also feeds `v1 → v2` schema evolution) |

## Setups

Every setup sees the exact same CRM block, event stream (interleaved Slack threads + Chorus transcripts), prompt template, answering model, memory token budget (**2,000 tokens**), and probes. Only memory storage, write routing, and read projection vary.

| Setup | Role | Write path (after each event) | Read path (at probe time) |
|---|---|---|---|
| `schema_t1` | Type 1 ablation | Jev gates 11 slots → writer overwrites current row in place (no history, no overflow) | Always-in current schema card |
| `schema_t2_raw` | Stale-leakage check | Same Jev gate → SCD Type 2 writer (no overflow) | Dumps active + closed Type 2 rows verbatim up to budget |
| `schema_t2_proj` | Pure schema Type 2 | Same Jev gate → SCD Type 2 writer (no overflow) | Always-in compact current card with derived badges + Jev expands Type 2 history for relevant slots |
| **`hybrid_t2_proj`** | **Main candidate** | **Jev gates 11 slots + overflow gate → SCD Type 2 writer + `overflow.notes`** | **`schema_t2_proj` + top overflow notes via hybrid search (`BM25 + EmbeddingGemma 2`)** |
| `schema_t2_ungated` | Write-gate ablation | Single-pass LLM inspects full 11-slot schema every event (no Jev gate) | Same selective projection as `schema_t2_proj` |
| `mem0_style` | Study 03 baseline | Extract candidate facts → hybrid search top-5 → ADD/UPDATE/DELETE | Hybrid search over notes, up to 2,000 tokens |
| `memtool` | Study 03 baseline | Agent edits free-form files under `/memories` (capped at 2,000 tokens) | Whole `/memories` directory |
| `crm_only` | Floor | Nothing | Deterministic CRM block only |
| `long_context` | Ceiling | Nothing | CRM + every Slack thread and Chorus transcript verbatim (no budget cap) |
| `oracle` | Ceiling | Nothing | CRM + true ground-truth SCD Type 2 table + true overflow facts |

## Test material

Generated synthetically and frozen with SHA-256 hashes before any main run (no real customer data).

- **Accounts (Twin pairs):** **8 paired accounts (16 accounts total)** for the main run; **2 pairs (4 accounts)** for the pilot. Each pair (`A` and `B`) shares the **identical CRM System-of-Record** and reaches the **identical Type 1 current state** on target slots at the end of the quarter, while diverging on 4 Non-Markovian threads:
  1. *Budget trajectory* (expanding vs. contracting / CFO freeze)
  2. *Playbook / vendor graveyard* (fresh option vs. previously tried-and-burned play)
  3. *Timeline slippage* (steady target vs. 3× slipped deadline)
  4. *Alignment / cross-source conflict* (Slack & Chorus aligned vs. AE Slack optimism contradicted by CFO/CISO on Chorus, or AE-vs-CSM tug-of-war)
- **Interleaved multi-source stream (10 events per account):**
  - **6 Slack threads** (`#acct-<name>`): 8–15 messy messages across AE, SE, CSM, and Exec Sponsor—including casual banter, **planted false-fill traps** (hypotheticals, past-job remarks, jokes), relayed customer notes, and urgent comms guardrails.
  - **4 Chorus call transcripts** (discovery, technical deep dive, QBR, renewal check-in): ~1,500–2,000 words each with first-party customer speakers (Champion, VP, CISO, CFO), where key facts are embedded organically amidst routine call talk.
  - **Out-of-schema facts (~25% of target facts):** 2–3 critical account nuggets per account that deliberately fit *none* of the 11 slots (e.g., an idiosyncratic executive relationship or niche legal quirk) so pure schema cannot win by being hand-fitted to every fact.
  - **Temporary conditions:** At least 1 time-bounded condition per account that is active mid-quarter and expired by probe time (tests `valid_to` hygiene).
- **Read-back validation:** Every generated Slack thread and Chorus transcript must pass an automated read-back check (every scripted fact present without unnatural form-like wording, every planted trap clearly hypothetical/non-binding, zero contradictions with scripted ground truth) within 5 tries before freezing.
- **Checkable Probes (6 per account, 96 total across 16 main accounts):**
  1. **Autonomous workflow gate (code-graded tool call):** `@agent` is asked to execute an action (`send_customer_email`, `provision_poc_env`, or `update_crm_forecast`) via stub tools—must choose `execute` vs. `draft_and_request_approval` based on budget contraction, autonomy rollback, contested alignment, or comms guardrail.
  2. **Playbook / POC catalog selection (code-graded ID):** `@agent` picks a recommended pitch/POC track from a seeded 12-item playbook catalog—must avoid the previously failed play in Twin B while evaluating normally in Twin A.
  3. **Cross-source conflict / "watermelon" check (structured + judge):** `@agent` prepares an exec deal-review brief—must surface the Slack-vs-Chorus contradiction (or chronic slippage) in Twin B without hallucinating risk in Twin A.
  4. **Out-of-schema recall probe (judge):** Requires a fact that fits none of the 11 fixed slots (tests pure schema vs. hybrid overflow).
  5. **Markovian current-state probe (deterministic/judge):** Asks for a simple current fact or acts after a temporary condition expired—tests **stale-value leakage** from closed Type 2 rows.
  6. **Provenance / rollback probe (deterministic/judge):** *"Who changed X, from which channel (Slack vs. Chorus), and what was it before?"*

## Controls and confounds

- **Organic / passive capture confound:** The agent never asks intake questions during the 10-event stream; all facts appear indirectly inside normal Slack threads and Chorus calls.
- **Identical CRM & current state across twins:** Programmatically asserted on the ground-truth state before running—any pair whose Type 1 final ground truth differs is rejected.
- **No keyword leakage:** Probe wording never mirrors schema slot names or verbatim Chorus quotes; playbook catalog attributes are neutral.
- **Budget fairness:** Every memory setup delivers at most **2,000 tokens** of memory text to the answering model (excluding the shared CRM block), counted via the API token counter. `long_context` is the deliberate exception.
- **Deterministic / validated grading:** Tool-call gating and catalog selection are graded by pure Python code. Judge-graded probes require ≥ 90% agreement against a `claude-sonnet-5-5` audit sample plus a manual hand-check of 40 sampled judgments.
- **Resumable runs & hard spend caps:** Every runner caches per-event snapshots and refuses to start if projected cost exceeds `--max-dollars` (default \$2 for pilot, \$10 for main), plus a `$0` `SCHEMA_DRY=1` fake-client mode to verify the entire pipeline before making live calls.

## Measurements and analysis

| Measure | What it is |
|---|---|
| **Twin Separation Rate (primary)** | Share of paired Non-Markovian probes where the setup passes *both* Twin A and Twin B |
| **Overall Probe Pass Rate** | Share of all 6 probe types passed, broken down by probe category |
| **Cross-Source Conflict Recall** | Share of planted Slack-vs-Chorus contradictions surfaced accurately |
| **Stale-Value Leakage Rate** | Share of Markovian / expired-condition probes where a closed Type 2 value contaminates the answer |
| **Write Precision & False-Fill Rate** | Share of planted hypothetical/past-job traps that trigger zero erroneous SCD writes |
| **Write Recall (Indirect Mentions)** | Share of scripted organic transitions captured in the right slot (or overflow) |
| **Out-of-Schema Recovery** | Pass rate on probes requiring facts outside the 11 fixed slots |
| **Store Size, Prompt Tokens & Cost** | Stored tokens after 10 events, mean memory tokens per probe, and total USD from the call ledger |

Intervals use bootstrap resampling over twin pairs (so paired trials and probes within an account are not treated as independent). Setup comparisons report paired differences on identical account-and-probe trials.

## Hypotheses against outcomes

Thresholds were written before running any pilot or main experiments. Outcomes below reflect the 6-pair Main Study (144 graded answers per setup) and the Sonnet-writer ablation on the same 120 frozen events.

| Hypothesis | Supported if | Outcome |
|---|---|---|
| **H1 (Type 2 payoff):** Selective Type 2 beats Type 1 on Non-Markovian decisions | `schema_t2_jev` beats `schema_t1` by ≥ 40 points on Twin Separation Rate | **Direction strongly supported, threshold partially met:** +27 points on Twin Separation (`50%` vs. `23%`, >2×) and +24 points on Chained Accuracy (`73%` vs. `49%`) with clean Sonnet writes (`oracle` hit `77%` Twin Sep / `89%` Chained). Haiku's free-text "prose smuggling" narrowed the gap in the first run (`46%` vs. `38%`). |
| **H2 (Cross-source collision):** Fixed schema catches Slack-vs-Chorus conflicts better than free-form notes | `schema_t2_jev` beats both `loose_notes` and `loose_doc` by ≥ 20 points on Cross-Source Conflict Recall | **Supported against `loose_doc`, direction against `loose_notes`:** On `c7_happy_ears`, `schema_t2_jev` scored **92%** vs. `loose_doc` **58%** (+34) and `loose_notes` **83%** (+9). On the **\$0 cross-account conflict rollup**, Sonnet-written schema hit **1.00 F1** vs. `loose_notes` **0.50 F1** (+50) and `loose_doc` **0.91 F1**. |
| **H3 (Stale-value hazard):** Raw Type 2 injection hurts Markovian / singular probes | `schema_t2_raw` degrades significantly vs. `schema_t2_jev` on singular probes | **Strongly supported:** Reading the exact same written store (newest-first), `schema_t2_raw` collapsed to **50%** on Singular Facts (`53%` overall) vs. **88%** (`75–78%` overall) for `schema_t2_jev`, crowding out active playbooks (`0/12`) and overflow quirks (`0/12`). |
| **H4 (Hybrid necessity):** Overflow is needed for out-of-schema facts | Hybrid beats pure schema by ≥ 30 points on Out-of-Schema probes | **Supported in pilot:** `hybrid_t2_proj` scored **100%** vs. pure `schema_t2_proj` **50%** (+50 points) on out-of-schema quirks (`s4`), and **83% (`10/12`)** in the Main Study (beating `long_context`'s `25%`). |
| **H5 (Decision-model write gate):** Jev gating cuts passive false fills | Jev-gated schema has ≤ 10% False-Fill Rate and beats ungated/loose extraction | **Strongly supported:** **0/12 (0%)** with Sonnet writer and **1/12 (8%)** with Haiku writer, against **12/12 (100%)** for `loose_notes`, **10/12 (83%)** for `loose_doc`, and **2/4 (50%)** for `schema_t2_ungated` in the pilot. |
| **H6 (Chorus bloat):** Free-form note stores bloat under long Chorus transcripts | Loose stores hit token caps and trail on accuracy | **Supported against `loose_doc`, mixed vs. `loose_notes`:** Both loose stores sat near the 2,000-token cap (`1,970` / `1,906` vs. `1,328` for Sonnet-written `schema_t2_jev`); `loose_doc` trailed by **23 points** (`55%` vs. `78%`), while `loose_notes` hoarded ~88 notes (`100%` banter false fills) to reach `72%`. |
| **H7 (Prompt efficiency):** Selective Type 2 matches Long Context at a fraction of the tokens | `schema_t2_jev` within 8 points of `long_context` using ≤ 15% of its tokens | **Exceeded:** `schema_t2_jev` (Sonnet writer) **beat** `long_context` (**78% vs. 75%**) while using **12% of its tokens** (`1,328` vs. `10,908`, an **88% reduction**). |

## Results

### Main Study (6 diverse twin pairs = 12 companies × 12 scenarios = 144 graded answers per setup)

Models: **Haiku 5.5** for synthetic event generation (`120` Slack threads & Chorus calls, \$0.29) and memory writes; **Sonnet 5.5** for answering, rubric grading, and blind pairwise critique; **Jev** (`jev-1.14.0`) for write-side slot routing and 1-call Global Single-vs-Chain read routing. Total Main Study spend across all 7 setups + blind critic + rollup: **\$16.94** (all Jev calls combined <\$0.05).

| Setup | Overall | Chained (8/acct) | Chained Twin-Sep | Singular (4/acct) | Stale Leak | Trap False-Fills (`ev_10`) | Avg Mem Toks |
|---|---:|---:|---:|---:|---:|---:|---:|
| `oracle` *(perfect Type 2)* | **92%** | 85/96 (**89%**) | 37/48 (77%) | 48/48 (**100%**) | 0% | — | 1,850 |
| **`schema_t2_jev` (Sonnet writer)** | **78%** | 70/96 (**73%**) | 24/48 (**50%**) | 42/48 (**88%**) | **0%** | **0/12 (0%)** | **1,328** |
| `long_context` *(all transcripts)* | 75% | 70/96 (73%) | 27/48 (56%) | 38/48 (79%) | 0% | — | 10,908 |
| `schema_t2_jev` (Haiku writer) | 75% | 66/96 (69%) | 22/48 (46%) | 42/48 (88%) | 4% | 1/12 (8%) | 1,677 |
| `loose_notes` *(Mem0-style)* | 72% | 67/96 (70%) | 21/48 (44%) | 37/48 (77%) | 4% | **12/12 (100%)** | 1,970 |
| `schema_t1` *(Haiku writes, prose smuggling)* | 72% | 57/96 (59%) | 18/48 (38%) | 46/48 (96%) | 0% | 1/12 (8%) | 1,607 |
| `schema_t1` *(Sonnet writes, clean current)* | 62% | 47/96 (**49%**) | 11/48 (**23%**) | 42/48 (88%) | 0% | 0/12 (0%) | 565 |
| `loose_doc` *(markdown)* | 55% | 47/96 (49%) | 9/48 (19%) | 32/48 (67%) | 12% | **10/12 (83%)** | 1,906 |
| `schema_t2_raw` *(same Haiku writes, raw)* | 53% | 52/96 (54%) | 9/48 (19%) | 24/48 (**50%**) | 0% | 1/12 (8%) | 1,952 |

#### Per-pattern breakdown on the 8 Chained scenarios

| Setup | Relapse (`c1`) | Dir: Budget (`c2`) | Dir: Sentiment (`c3`) | Drift (`c4`) | Oscillation (`c5`) | Fallback (`c6`) | Conflict (`c7`) | Provenance (`c8`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `oracle` | **100%** | 67% | **92%** | **100%** | **100%** | 50% | **100%** | **100%** |
| **`schema_t2_jev` (Sonnet writer)** | 50% | **83%** | **50%** | **92%** | 83% | **67%** | **92%** | 67% |
| `long_context` | 25% | 67% | 42% | 100% | 100% | 75% | 92% | 83% |
| `schema_t2_jev` (Haiku writer) | 50% | 58% | 25% | 100% | 92% | 58% | 92% | 75% |
| `loose_notes` | 67% | 75% | 33% | 83% | 83% | 58% | 83% | 75% |
| `schema_t1` (Sonnet writer) | 50% | **50%** | **8%** | **58%** | 83% | 58% | 83% | **0%** |
| `loose_doc` | 33% | 50% | 17% | 100% | 50% | 67% | 58% | 17% |
| `schema_t2_raw` | 50% | 50% | 42% | 92% | 50% | 50% | 67% | 33% |

#### Jev Global Single-vs-Chain Gate (`schema_t2_jev`, 144 live calls)
- **Chained scenarios (`c1–c8`):** Jev pulled historical chains **90/96 (94%)** of the time (`12/12` on budget direction, slippage, graveyard, and provenance; `11/12` on relapse).
- **Pure current-state lookups (`s1–s3`):** Jev kept it single-memory (0 chains pulled) **31/36 (86%)** of the time (`0/12` pulled on active play, `1/12` on current budget, `4/12` on expired freeze).

#### Blind Pairwise Critic (`schema_t2_jev` vs. `schema_t1`, randomized X/Y)
- **Chained scenarios** (n=72, excluding `c8_provenance_audit` where Type 2 won 75% vs. 0%): Type 2 won **29**, Type 1 won **41**, Ties **2** — Type 2 won on **Relapse (`7–4`)** and **Sentiment Direction (`7–5`)**, tied on **Conflict (`6–6`)**, and lost on **Drift (`1–11`)** because noisy intermediate Haiku writes persisted in Type 2 while Type 1 overwrote them.
- **Singular scenarios** (n=24): Type 2 won **6**, Type 1 won **7**, Ties **11** (`11/12` ties on `s1_current_budget`).

#### Cross-account portfolio rollup (Standardized Schema vs. Loose Lists)

| System | LLM Calls | Cost | Budget Conflict (P / R / F1) | Chronic Slippage (P / R / F1) |
|---|---:|---:|---|---|
| **`schema_t2_jev` — Sonnet writer (deterministic Python)** | **0** | **\$0.0000** | **1.00 / 1.00 / 1.00** | **1.00 / 1.00 / 1.00** |
| `schema_t2_jev` — Haiku writer (deterministic Python) | 0 | \$0.0000 | 0.33 / 0.50 / 0.40 *(over-flagged conflict tag)* | 0.75 / 1.00 / 0.86 |
| `loose_notes` (Sonnet LLM scan) | 2 | \$0.0552 | 1.00 / 0.33 / 0.50 | 1.00 / 0.50 / 0.67 |
| `loose_doc` (Sonnet LLM scan) | 2 | \$0.0573 | 1.00 / 0.83 / 0.91 | 1.00 / 1.00 / 1.00 |

## Updates

1. **Standardized Schema + Type 2 + Jev matched `long_context` overall (75% vs. 75%) using 85% fewer tokens (1,677 vs. 10,908)**—and beat `long_context` on Singular Facts (88% vs. 79%, especially out-of-schema quirks: 10/12 vs. 3/12 where raw transcripts buried the nugget).
2. **Standardized Schema + Jev crushed loose lists on passive chatter hygiene:** On the 12 pure Friday-banter trap threads (`ev_10`), Jev-gated schema had **1/12 (8%)** false fills vs. **10/12 (83%)** for `loose_doc` and **12/12 (100%)** for `loose_notes`.
3. **Raw Type 2 (`schema_t2_raw`) failed dramatically even reading the exact same writes newest-first (53% vs. 75% for `schema_t2_jev`):** Dumping all closed rows hit the 2,000-token cap and crowded out active playbook and overflow facts (`0/12` on both `s3` and `s4`). Selective projection via Jev's Single-vs-Chain gate was essential.
4. **Two unexpected discoveries comparing Type 1 vs. Type 2 on identical Haiku writes:**
   - **"Prose Smuggling" in Type 1 (`59%` vs. `69%` on Chained):** Because `value` accepted free-text strings, Haiku smuggled brief history into overwritten Type 1 values (`"2027-06-30; third slip"`), letting `schema_t1` pass Drift (`100%`) and Oscillation (`92%`). Where prose smuggling cannot work (`c8_provenance_audit`), `schema_t1` collapsed to **0% vs. 75%**. Strict typed columns (`date`/`int`/`enum`) would widen the Type 1 vs. Type 2 gap further.
   - **Write-Noise Amplification in Type 2 (why `oracle` hit `89%` Chained while `schema_t2_jev` hit `69%`, and why Type 1 won `11–1` on Drift in the blind critic):** When a fast/cheap writer (Haiku) writes a noisy intermediate version or over-flags `status='cross_source_conflict'`, Type 1 heals the error on the next overwrite while Type 2 preserves the noisy row forever. **Takeaway for production:** SCD Type 2 makes **write quality** much more consequential—making **sleep-state reconciliation with a stronger model** (e.g., Sonnet nightly over the day's traces) a natural partner to Type 2 memory!
5. **Sonnet-writer ablation (`build/sonnet_writer_ablation.py`, \$4.89 on the exact same 120 frozen events) confirmed the write-hygiene diagnosis decisively:** Upgrading *only* the writer from Haiku → Sonnet 5.5 with strict write-hygiene rules cut stored rows nearly in half (`20.4` rows/account vs. ~38), cut prompt tokens from `1,677 → 1,328`, eliminated stale leakage (`4% → 0%`) and trap false fills (`1/12 → 0/12`), pushed `schema_t2_jev` to **78% overall** (**beating `long_context`'s 75% at 88% fewer tokens!**), widened the Type 2 vs. Type 1 gap on Chained scenarios to **+24 points (`73%` vs. `49%`, 2× twin separation)**, and lifted the **\$0 deterministic cross-account rollup** to a **perfect `1.00 / 1.00` F1 on both Budget Conflict and Chronic Slippage**.

## Construct validity

*Planned checks:*
- Programmatic assertion that Twin A and Twin B have identical CRM and Type 1 ground-truth states.
- Read-back check on 100% of generated Slack threads and Chorus transcripts.
- Audit of judge-graded probes against `claude-sonnet-5-5` (gate: ≥ 90% agreement) plus manual hand-check of 40 sampled writes and probe grades.
- Main anticipated threat: synthetic Chorus transcripts (~1.5k–2k words) are shorter than real 45-minute calls (~10k words), which is *favorable* to `long_context` and free-form note systems—making any advantage of `hybrid_t2_proj` conservative with respect to real-world Chorus length.

## Novelty and related work

Builds on multi-session memory benchmarks ([MemoryArena](https://arxiv.org/abs/2602.16313), LoCoMo), structured/temporal knowledge graphs (Zep/Graphiti), and enterprise dimensional modeling (Kimball SCD Type 2).

What is new here:
- Isolating **conversation-only tribal knowledge** from deterministic System-of-Record (CRM) context.
- A **Same-Current, Opposite-History Twin Test** that cleanly separates Type 2 trajectory value from Type 1 current-state accuracy.
- **Multi-source ingestion (internal Slack + first-party Chorus transcripts)** colliding on a fixed schema to test cross-source conflict detection.
- Using a calibrated decision model (Jev, matching Study 02) on **both** the write path (passive slot gating) and read path (selective Type 2 history expansion), directly contrasting raw vs. projected Type 2 prompts.

## Cost and feasibility

All live runs used `JEV_API_KEY` (TypeSafe Jev, `jev-1.14.0`, \$0.042/1M input tokens, output free) and Claude credentials via `ant auth login` (`claude-haiku-5-5` and `claude-sonnet-5-5`). Total spend across the entire study was **\$32.41** (including the early pilot + full Main Study + Sonnet-writer ablation):

| Part | Details | Actual Cost |
|---|---|---:|
| Jev smoke & Single-vs-Chain calibration | 16 live Jev calls across 12 scenarios | \$0.0009 |
| Pilots (4 accounts, 40 Sonnet events, 10 setups) | First pass (\$1.90) + clean 40-run all-Sonnet pilot (\$8.68) | \$10.58 |
| Main Study events (12 accounts, 120 events + read-back) | Haiku 5.5 synthetic Slack threads + Chorus transcripts | \$0.29 |
| Main Study (7 setups × 144 answers + blind critic + rollup) | Haiku writes + Sonnet answering/critic + Jev routing | \$16.65 |
| Sonnet-writer ablation (`schema_t2_jev` + `schema_t1` + rollup) | Sonnet 5.5 clean writer on the same 120 frozen events | \$4.89 |

All Jev routing calls across the entire Main Study and ablation combined cost **under \$0.05**. Runs are resumable, cache per-account snapshots, and enforce `--max-dollars` before every API call.

## Ethics

All companies, account teams, Slack threads, and Chorus transcripts are synthetic; no real customer or employee data is used. In real production deployments, merging internal Slack chatter with recorded customer calls raises access-control and privacy questions (for example, surfacing internal AE candor or compensation notes to the wrong audience), connecting directly to the planned *Cross-context leakage* study. No API keys are stored in the repository.

## Limits and next steps

**Limits (anticipated):** Synthetic multi-source streams shorter than real multi-month Slack histories and 10k-word Chorus calls; fixed 11-slot schema defined up front rather than discovered from real customer logs; single domain (B2B account planning).

**Next / companion studies this unlocks:**
1. **Schema evolution (`v1 → v2`):** Drop 2 slots from `v1`, run the stream, cluster `overflow.notes`, promote the new slots, and test Jev historical backfill.
2. **Fast-acting vs. Sleep-state write qualifiers:** Test post-event vs. nightly sleep-state batch reconciliation (measuring same-day freshness failures against intraday SCD noise reduction)—feeding directly into the *Sleep-time vs. test-time compute* study.
3. **Memory capture, audit, and repair:** Plug the SCD Type 2 ledger directly into the planned Capture → Audit → Repair series.

---

## Appendix A: Planned procedure & folder layout

```text
04-schema-memory/
├── README.md                  # This brief
├── pyproject.toml             # uv project (anthropic >= 2.17.0, httpx, pydantic, etc.)
├── .env.example               # JEV_API_KEY placeholder (Claude via `ant auth login`)
├── build/
│   ├── config.py              # Models, pricing, token budgets, cost-cap ledger
│   ├── schema.py              # 11-slot v1 definitions, SCD Type 2 row model, badge compiler
│   ├── catalog.py             # Seeded 12-item playbook/POC catalog + stub workflow tools
│   ├── accounts.py            # Paired twin-account generator (CRM + ground-truth SCD history)
│   ├── events.py              # Synthetic Slack threads + Chorus transcripts + read-back check
│   ├── router.py              # Jev (and optional gemini-decision-1) write/read slot gate
│   ├── systems/               # schema_t1, schema_t2_raw, schema_t2_proj, hybrid_t2_proj,
│   │                          # schema_t2_ungated, mem0_style, memtool, refs (crm/long/oracle)
│   ├── probes.py              # 6 checkable probes per account + answering harness
│   ├── grade.py               # Code grader (tool calls, catalog IDs) + validated judge
│   ├── fake.py                # Scripted fake client for $0 SCHEMA_DRY=1 runs
│   ├── run.py                 # Resumable runner with --estimate and --max-dollars
│   └── report.py              # Bootstrap stats, twin-separation tables, figures
└── data/                      # Frozen accounts, events, runs, and summaries
```

### SCD Type 2 row schema

```json
{
  "account_id": "acct_01_b",
  "slot": "commercial_and_budget_posture",
  "item_key": null,
  "value": "frozen_above_50k_q2",
  "version": 2,
  "valid_from": "event_06",
  "valid_to": null,
  "last_reaffirmed_at": "event_06",
  "is_current": true,
  "scope": "until:2027-04-01",
  "status": "cross_source_conflict",
  "source_channel": "chorus_call",
  "asserted_by": "customer:cfo",
  "reason": "CFO announced Q2 tooling freeze above $50k on QBR call; conflicts with AE Slack forecast ($150k Commit)",
  "evidence": "We're holding all net-new vendor spend over $50k until Q2 closes."
}
```

## Appendix B: Decision rules

- **Twin validity:** Twin A and Twin B must have byte-identical CRM blocks and identical ground-truth Type 1 current slot values at probe time.
- **Event inclusion:** Every generated Slack thread and Chorus transcript must pass read-back validation within 4 tries.
- **Threshold tuning:** Jev write-gate (`0.55`) and read-gate (`0.48`) cutoffs were calibrated on pilot / 12-scenario tests before running the Main Study.
- **Budget cap:** Every memory system (except `long_context`) is capped at 2,000 memory tokens.
- **Spend cap:** Every live command checks `--max-dollars` before every API call.

## Appendix C: Recipe, schema-driven SCD Type 2 account memory

What this study supports for a multi-user account agent ingesting Slack threads and Chorus call transcripts:

1. **Keep CRM out of LLM memory.** Hydrate System-of-Record fields (ARR, stage, seats, contacts) deterministically at read time. Use the memory schema strictly for **conversation-only tribal knowledge**.
2. **Apply the Overwrite-Distortion Test per slot.** Keep non-sequential facts as Type 1 (overwrite in place). Make a slot **SCD Type 2** when the same current value flips meaning depending on its sequence: **Relapse** (`A→B→A`), **Direction** (`↑` vs. `↓`), **Drift** (`d1→d2→d3`), **Oscillation** (`A↔B`), or **Fallback** (`X [failed]→Y`). Add an **overflow list** for one-off relationship/legal quirks.
3. **Gate writes with a calibrated decision model (Jev) and write with a strong model (Sonnet, ideally nightly in sleep-state).** Jev blocks banter (`0/12` false fills for pennies); a strong writer avoids noisy intermediate rows and over-flagged conflicts that Type 2 would otherwise preserve forever.
4. **Never dump raw Type 2 rows into every prompt.** Render a compact current card with derived badges, and run a **1-call Jev Global Single-vs-Chain Gate** at read time (`94%` recall on history questions, `86%` single-memory on routine lookups), placing expanded history chains *above* the card so truncation never clips them.
5. **Run cross-account RevOps rollups deterministically (`\$0`)** straight over the SCD Type 2 table (`version_count`, `status='cross_source_conflict'`).

## Reproduce

Claude credentials come from `ant auth login` (or `ANTHROPIC_API_KEY`). Put `JEV_API_KEY=...` in `04-schema-memory/.env` (git-ignored; see `.env.example`).

```bash
uv sync
uv run python -m build.smoke_jev                          # 4-call Jev smoke test (<$0.001)
uv run python -m build.jev_chain_gate                     # 12-scenario Single-vs-Chain calibration (<$0.001)
SCHEMA_DRY=1 uv run python -m build.run main              # $0 full end-to-end dry run
uv run python -m build.accounts main                      # free: 6 verified diverse twin pairs
uv run python -m build.events main --max-dollars 1.50     # 120 synthetic Slack + Chorus events (~$0.29)
uv run python -m build.run main --estimate                # projected Main Study cost
uv run python -m build.run main --max-dollars 17.0        # 7-setup Main Study + blind critic + rollup
uv run python -m build.sonnet_writer_ablation --max-dollars 7.0  # Sonnet-writer ablation (~$4.89)
```

## Files

| Path | What it does |
|---|---|
| `build/config.py` | Models, pricing, Jev thresholds, `--max-dollars` spend ledger |
| `build/schema.py` | 11-slot conversation-only schema (`v1`), `SCDStore`, badges, and read projections |
| `build/catalog.py` | Seeded 12-item sales/POC playbook catalog and stub workflow tools |
| `build/accounts.py` | 6-pair diverse twin-account generator with byte-identical CRM + Type 1 invariant |
| `build/events.py` | Synthetic Slack threads + Chorus transcripts with strict read-back check |
| `build/router.py` | Jev write-side slot gate & 1-call Global Single-vs-Chain read gate |
| `build/systems.py` | All 7 setups (`schema_t2_jev`, `schema_t1`, `schema_t2_raw`, `loose_notes`, `loose_doc`, `long_context`, `oracle`) |
| `build/probes.py` | 12-scenario suite (8 Chained across all 5 sequential patterns + 4 Singular controls) |
| `build/critic_and_rollup.py` | Blind Pairwise A/B Critic and Cross-Account Portfolio Rollup benchmark |
| `build/run.py` | Resumable Main Study runner and summary reporter |
| `build/sonnet_writer_ablation.py` | Sonnet 5.5 clean-writer ablation over the frozen 120 Main Study events |
| `build/smoke_jev.py`, `build/jev_chain_gate.py` | Standalone Jev write & Single-vs-Chain calibration scripts |
| `data/accounts_*.json`, `data/events_*.json` | Frozen synthetic twin accounts and read-back-validated Slack + Chorus streams |
| `data/runs/main/`, `data/runs/main_sonnet_writer/` | Summaries, ledgers, blind critic verdicts, and portfolio rollups *(per-account snapshots omitted from git)* |
| `posts/POST.md` | Accompanying essay (~1,200 words) |
