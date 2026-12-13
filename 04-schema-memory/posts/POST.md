# Schema-Driven Agent Memory and Type 2 Snapshots

*A fixed conversation-only schema with versioned history and a fast decision model beat dumping every transcript into context—using 88% fewer tokens, zero banter pollution, and \$0 cross-account rollups.*

## Why I looked at this

In [my last study](https://github.com/taylor-ortiz/micro-research/tree/main/03-memory-autopsy), short notes that overwrite old facts beat append-only logs on shared group memory. That immediately raised a harder question for what we're building at work: an account-planning agent that sits in a team's Slack channel (`#acct-acme`) and also reads customer call transcripts from Chorus over months.

Most static facts about a customer already live in Salesforce—ARR, stage, seats, formal contacts. Extracting those from chat is wasted work. What never makes it cleanly into CRM is tribal knowledge: who actually blocks the deal, what pitch blew up two months ago, whether the real budget is expanding or frozen, and whether the AE's Slack forecast clashes with what the CFO actually said on a recorded call.

If you store that tribal knowledge as a loose list of notes, it fills up with chatter and you can't query across accounts. If you store it in a fixed schema and simply overwrite each field when it changes (Type 1), you keep it tidy—but you erase *how you got there*. I wanted to test whether borrowing **Slowly Changing Dimension (SCD) Type 2** from data warehousing—keeping versioned snapshots per field, and only pulling the historical chain when a question actually needs it—lets an agent make measurably better decisions.

## The setup: same current state, opposite trails

Picture two versions of the same enterprise customer, Northstar Logistics, each going through 10 conversations over six months (6 messy internal Slack threads plus 4 Chorus customer calls). At the end of the quarter, **both versions have the exact same Salesforce record and the exact same current memory values**: a \$50,000 budget cap, a June 30 close date, neutral sentiment, an open CISO audit-log objection, an active Guided Pilot, and `act_and_report` bot autonomy.

The only difference is the **sequence that came before**:

- **Relapse (`A → B → A`):** On Version A, the CISO raised audit logs for the first time today. On Version B, she raised it in February, signed off in March, and it just resurfaced.
- **Direction (`↑` vs. `↓`):** Version A's budget climbed `\$20k → \$35k → \$50k` and sentiment recovered `frustrated → cautious → neutral`. Version B slid `\$150k → \$90k → \$50k` (a CFO freeze clashing with the AE's Slack Commit) and cooled `delighted → warm → neutral`.
- **Drift (`d1 → d2 → d3 → d4`):** Version A picked June 30 on day one. Version B slipped three times (`Mar → Apr → May → Jun`).
- **Oscillation (`A ↔ B`):** Version A agreed on auto-emails once and never touched it. On Version B, the AE and CSM toggled it back and forth four times.
- **Fallback (`X [failed] → Y`):** Version A chose the Guided Pilot first. Version B tried a self-serve developer sandbox first and the CISO killed it over governance.

I also slipped in Friday-morning Slack banter traps (*"three coffees, confetti emoji, still good for Tuesday sync?"*), an expired Q1 code freeze, and one out-of-schema executive quirk per account (*"their CTO used to report to our CEO at Stripe"*).

## What I found

- **Standardized Type 2 + Jev beat dumping every transcript into context (`78%` vs. `75%`) while using 88% fewer tokens (`1,328` vs. `10,908`).** It tied raw transcripts on history-dependent questions (`73%` vs. `73%`) and beat them on routine/quirk lookups (`88%` vs. `79%`), where 11,000 words of raw chat buried small details.
- **Type 2 crushed overwrite-only Type 1 by +24 points on history questions (`73%` vs. `49%`)** off the exact same written store—with zero penalty on simple current-state lookups (`88%` vs. `88%`, 0% stale leakage).
- **Jev solved both write hygiene and the "single memory vs. chained memory" decision for under \$0.05 total.** It ignored Friday banter on **12 of 12** threads (`0%` false fills, against `100%` for Mem0-style bullet lists and `83%` for markdown notes), pulled historical chains on **94%** of history questions, and stayed single-memory on **86%** of simple lookups.
- **Write quality matters way more for Type 2 than Type 1.** With a cheap writer (Haiku), noisy rows lingered forever and dragged accuracy down to `75%` (and tanked cross-account conflict queries to `0.40` F1). Upgrading *only* the writer to Sonnet 5.5 cut store bloat in half, boosted accuracy to `78%`, and made **\$0 deterministic cross-account rollups** hit a perfect **1.00 F1** on both budget conflicts and chronic slippage.

## What I expected

Going in, I expected selective Type 2 to beat Type 1 on history questions, and I expected dumping raw Type 2 rows into the prompt to leak stale values. Both happened—raw Type 2 fell all the way to `53%` overall (`50%` on simple lookups) even reading the exact same database newest-first.

Two things genuinely surprised me. First, when a schema field accepted free-text strings, the Haiku writer often **"smuggled" history into the Type 1 string** (writing `"2027-06-30; third slip"`), letting Type 1 pass more drift tests than I expected until we kept current values clean. Second, **Type 2 amplifies bad writes**: on a healthy account, Haiku once overwrote the June 30 close date with a random *"May 5 architecture review"* meeting and tagged normal `\$20k → \$50k` budget growth as a `cross_source_conflict`. Type 1 heals noisy writes on the next overwrite; Type 2 remembers them forever.

## How I tested it

I generated **6 diverse twin pairs (12 companies)** across different industries, budgets (`\$40k–\$120k`), deadlines, killed playbooks, objections, and quirks—120 synthetic Slack threads and Chorus transcripts in total, each checked by a read-back validator. At the end of each account's timeline, Claude Sonnet 5.5 answered **12 questions** (8 chained history scenarios across all 5 patterns plus cross-source conflicts and provenance, and 4 singular current-state/quirk checks)—**144 graded answers per design**.

I compared seven setups: a standardized 11-slot schema + overflow under **Type 2 + Jev Single-vs-Chain routing**, **Type 1 overwrite-only**, and **Type 2 raw dump** (all reading the exact same written store); two loosely typed baselines (**Mem0-style bullet list** and **single markdown file**); **all 10 raw transcripts**; and a **perfect cheat sheet (`oracle`)**. After seeing Haiku's write noise, I re-ran the schema write pass with **Sonnet 5.5** on the exact same 120 frozen events. Total spend across pilots, the 1,008-answer main run, blind pairwise critic, and Sonnet-writer ablation: about **\$32** (all Jev routing combined: under \$0.05).

## What happened

| Setup | Overall | History *(8/acct)* | Simple *(4/acct)* | Banter False-Fills | Avg Tokens |
|---|---:|---:|---:|---:|---:|
| Perfect cheat sheet (`oracle`) | 92% | 89% | 100% | — | 1,850 |
| **Schema Type 2 + Jev (Sonnet writer)** | **78%** | **73%** | **88%** | **0/12 (0%)** | **1,328** |
| All 10 transcripts (`long_context`) | 75% | 73% | 79% | — | 10,908 |
| Schema Type 2 + Jev (Haiku writer) | 75% | 69% | 88% | 1/12 (8%) | 1,677 |
| Free-form bullet list (`loose_notes`) | 72% | 70% | 77% | 12/12 (100%) | 1,970 |
| Schema Type 1 (same Sonnet writes) | 62% | 49% | 88% | 0/12 (0%) | 565 |
| Markdown file (`loose_doc`) | 55% | 49% | 67% | 10/12 (83%) | 1,906 |
| Schema Type 2 raw dump | 53% | 54% | 50% | 1/12 (8%) | 1,952 |

Three results stand out. First, **how you surface Type 2 is everything**: reading the exact same store, selective Jev routing scored `75–78%` while dumping every Type 2 row raw dropped to `53%`. Second, on clean Sonnet writes, Type 2 beat Type 1 by **+33 points on budget direction** (`83%` vs. `50%`), **+42 on sentiment direction** (`50%` vs. `8%`), **+34 on timeline drift** (`92%` vs. `58%`), and **+67 on provenance** (`67%` vs. `0%`). Third, for leadership rollups across all 12 accounts (*"which deals have a Slack-vs-Chorus budget conflict or slipped 3+ times?"*), **one line of Python over the Sonnet-written schema got `1.00` F1 on both for \$0 and 0 LLM calls**, while scanning the free-form bullet list with Sonnet cost tokens and only hit `0.50` and `0.67` F1.

## What I'd do with this

If I were building shared account memory across Slack and Chorus tomorrow:

- **Never extract what CRM already owns.** Hydrate System-of-Record fields deterministically; reserve LLM memory for conversation-only tribal knowledge plus a small overflow bucket.
- **Use one write pipeline with a per-slot Type 1 / Type 2 flag.** Make a slot Type 2 whenever overwriting it can flip what the current value means (Relapse, Direction, Drift, Oscillation, Fallback).
- **Use a fast decision model (Jev) as both bouncer and traffic cop.** Gate writes so banter never enters the store, and run a 1-call Global Single-vs-Chain check at read time so simple lookups never pay for—or get confused by—history.
- **Write Type 2 with a strong model in sleep-state.** Because Type 2 keeps mistakes forever, spend the extra pennies to run Sonnet nightly over the day's Slack + Chorus traces instead of trusting a fast, noisy writer.

## What I can't claim yet

- **The conversations are synthetic,** and the Chorus calls (~700–900 words) are shorter than real 45-minute recordings (~10k words)—which actually makes `long_context` look stronger here than it would after six months of real calls.
- **The 11-slot schema was defined up front.** How to cluster overflow notes and migrate a schema (`v1 → v2`) over time is still untested.
- **Events happened days apart,** so post-conversation writes behaved like nightly sleep-state. Testing same-day bursts (real-time guardrails vs. nightly consolidation) is a natural next study.

The full research brief, code and data are here: [GitHub](https://github.com/taylor-ortiz/micro-research/tree/main/04-schema-memory)
