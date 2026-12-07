# 03 · Tracing loss in shared agent memory

Research brief, Dec 2026. Code and data are in this folder; see [Reproduce](#reproduce) and [Files](#files) at the end. The essay is [posts/POST.md](posts/POST.md).

## Summary

**When a shared agent memory lost something a group had told it, it was rarely because it forgot.** Only 4 of 118 misses across the four main designs came from something being saved and then erased. Most were saved but never found by search, or saved and then not acted on, usually because the change was passed on by someone else.

**Research question:** when several people share one agent memory across many separate chats, at which step and in which chat is a requirement lost, and does that differ by memory design?

Four memory designs ran on the same 15 synthetic group trips (3, 6 and 10 chats), where travelers talk to one assistant one at a time and share one memory store. The append-only log stored everything but lost it at search: its recall fell from 73% on 3-chat trips to 34% on 10-chat trips. The three note-keeping designs scored 93–97% on the final plan and 92% on recall. A check of the real Mem0 library scored below the Mem0-paper design (90% vs 98% on plans) because version 2.2.1 only adds memories and never updates or deletes them.

## Background

[Study 02](../02-memory-routing/) found that retrieval, not reading, decides whether a memory gets used: once the right memory reached the prompt, Haiku and Sonnet used it almost every time. That study froze the store. Real stores are written by a model, session by session, so a requirement can also be lost before retrieval ever runs.

[MemoryArena](https://arxiv.org/abs/2602.16313) (He et al., 2026) tests agent memory on interdependent multi-session tasks. Its group travel task, where travelers join an itinerary one at a time and add their own constraints, was the hardest of its environments, and external memory systems such as Mem0 and Letta did not reliably beat long context. It reports how often systems fail, not where. This study adds the where.

The practical motivation is a decision at Ping: whether a customer chat agent should keep account-level memory shared by several users of one account. Travelers joining one trip are a direct stand-in for several users writing to one account's memory, including one user's statement appearing to override another's.

## Working assumptions

Credences were drafted before the main run:

- 70%: the most common first failure differs between at least three of the four designs.
- 65%: Mem0-style memory loses more requirements after capture (overwritten or deleted) than any other design.
- 60%: the raw log's failures are mostly "not retrieved".
- 75%: with a Sonnet planner, "retrieved but not applied" is under 20% of all failures, as in study 02.
- 55%: revised requirements are lost more often than requirements that were never revised.
- 50%: long context beats every memory system on satisfaction at 10 chats, as MemoryArena found.

## Theory

A requirement must survive four steps to shape the final plan: capture in the chat where it is said, survival through every later write, retrieval at planning time, and application by the planner. Designs differ in which step they put at risk. A raw log never rewrites, so it can only fail at retrieval. Designs that consolidate (extract, merge, delete, or rewrite a bounded block) trade retrieval risk for write risk, and the write risk grows with each later chat that touches the store.

Shared memory adds a specific hazard. When traveler B says "I'm happy to hike," a consolidating design may treat it as an update to traveler A's "no hikes" and delete A's requirement. That is a write-time error a raw log cannot make.

Falsifiable predictions:

- The share of first failures that happen after capture rises with trip length for consolidating designs, and stays near zero for the raw log.
- Mem0-style deletions often come from a chat whose traveler is not the requirement's owner.
- Failures at application are rare with a Sonnet planner, so the differences between designs come from capture, survival and retrieval.

## Subject and contrast

**Subject:** four memory designs, each run by Claude Haiku 5.5 for all memory work, with Claude Sonnet 5.5 writing the final plan from whatever memory reaches it. Holding both models fixed means differences come from the design, not the model.

**Contrast:** the planner model. Every run also replans with Haiku 5.5 on the same final memory. If the bottleneck is upstream of the planner, the failure shares should barely move. If Haiku misreads more, "not applied" should grow.

## What counts as proof

Every failure must trace to a stored state, not a guess. The harness saves a full copy of each design's store at the end of every chat, and the exact memory text the planner received.

**Snapshot check.** For each snapshot, Haiku reads the store and labels every requirement introduced so far as current (the latest version is stated), conflicted (old and new both stated, or the new one marked unconfirmed), stale (an older or retracted version is stated) or absent.

**First failure.** Each violated live requirement gets exactly one first failure, the first step in this order that went wrong:

- **Never captured.** Not current in the snapshot at the end of the chat where its current version was said.
- **Lost later.** Current at capture, then absent or stale in a later snapshot.
- **Not retrieved.** Current in the final store, but not in the memory text the planner received.
- **Not applied.** In the planner's memory text, and the plan still violates it.

**Per-chat recall.** Before each new chat, each design answers "what has the group asked for so far that still applies?" from its memory alone, within the same budget, and a grader marks each live requirement.

Not claimed: why a model wrote what it wrote. The trace says where and when, not the reasoning behind it.

## Setups

Every setup sees the same chats in the same order and ends the same way: a fixed planning request ("Please put together the final 3-day itinerary for the whole group"), answered by Sonnet 5.5 with the catalog and at most 1,500 tokens of memory in its prompt. Only how memory is written and fetched changes.

| Setup | Role | Write (after each chat) | Read (at planning) |
|---|---|---|---|
| Log: append-only | Memory system | Every turn appended verbatim, tagged with the traveler's name. No model call. | Shared search over turns, top results up to 1,500 tokens |
| Mem0-style: extract, then update | Memory system | Haiku extracts candidate facts. For each, shared search finds the 5 most similar stored memories, and Haiku chooses ADD, UPDATE, DELETE or NOOP. | Shared search over memories, up to 1,500 tokens |
| MemGPT-style: core block plus archive | Memory system | Haiku edits an 800-token core block and an archive with tools: core append, core replace, archive insert, archive search. Up to 8 tool rounds. | The whole core block, plus archive search filling the rest of the 1,500 |
| Memory tool | Memory system | Haiku edits files under /memories with the API's memory tool (memory_20250818). The directory is capped at 1,500 tokens. | The whole directory |
| Mem0 library 2.2.1 | Check | The real mem0ai package: its own extraction, storage, dedup and hybrid search, with Haiku and EmbeddingGemma 2 swapped in. | Its own search, up to 1,500 tokens |
| Long context | Reference | Nothing | Every chat's full transcript, no budget |
| Oracle | Ceiling | Nothing | The true live requirement list |
| No memory | Floor | Nothing | Nothing |

**Shared search.** BM25 plus EmbeddingGemma 2 (`google/embeddinggemma-2`, run locally), merged by reciprocal rank fusion. The query is the planning request or the recall question, so search gets no hint of which requirements exist.

**When memory is written.** All designs process each chat once, after it ends, with the full transcript. MemGPT-style and the memory tool choose what to edit inside that pass; they do not edit mid-conversation.

**Fidelity.** These are re-implementations of each design's memory mechanics, not the vendor software. Mem0-style follows the [Mem0 paper](https://arxiv.org/abs/2504.19413)'s extract-then-update loop; MemGPT-style follows the Letta core and archival design; the memory tool is Anthropic's own tool definition with a local handler. The real Mem0 library ran on 12 trips as a check. Letta needs its own server, so MemGPT-style was not compared with it.

## Test material

Generated, not taken from MemoryArena: its released travel data has no per-session ground-truth list of live requirements, and its group-travel scores are near zero, which leaves no room to see differences.

**Trips.** 15 synthetic group trips to one fictional city, 3 days each: 5 trips of 3 chats, 5 of 6 and 5 of 10 (95 chats). Chat 1 is the organizer. Each later chat is one traveler talking to the same assistant, which shares one memory store across the trip.

**Catalog.** 12 hotels, 30 restaurants and 23 activities with checkable attributes: price, neighborhood, features such as a pool or step-free access, dietary options, allergen flags, activity type and start time. Every plan picks from it by ID, so every requirement is graded by code.

**Requirements.** Each traveler adds 2–3 requirements drawn from 13 types: hotel price cap, hotel feature, area to avoid, diet at every meal, allergy, restaurant price cap, no activity type, at least one activity of a type, must-do activity, no early starts, step-free activities, fixed meal, and free slot. 41% of later chats (33 of 80) change an earlier requirement, sometimes on someone else's behalf, and every 10-chat trip has one traveler drop out, which retracts that traveler's requirements. A solver checks that every trip's final requirement list has at least one valid plan.

**Chats.** Python writes each chat's script. Haiku 5.5 writes the small talk (questions about the city, stories, an abandoned idea) and, separately, one short exchange per requirement in the traveler's own words. Code splices the exchanges into the small talk, for chats of about 1,200–1,400 words where requirements are a small share of the text. A Haiku read-back check must recover exactly the scripted requirements, with no added conditions, nothing undercut by a later line, and no he/she for travelers; a failing chat is regenerated, up to 6 tries.

## Controls and confounds

- **Held fixed:** trips, chat order, catalog, planning request, prompts, models (Haiku 5.5 for memory work, Sonnet 5.5 planner), the 1,500-token memory budget and the grader.
- **Randomness:** temperature can't be set on current Claude models, so every setup ran twice per trip.
- **Budget fairness:** every memory design delivers at most 1,500 tokens to the planner, re-counted with the token-counting endpoint. Long context is the one deliberate exception.
- **Write-time budget:** MemGPT-style's core block (800 tokens) and the memory tool's directory (1,500 tokens) are capped by the handler. Running out of room is part of what is tested.
- **Leakage:** requirement wording never matches the planning request, and the catalog does not hint at which attributes matter.
- **Grader:** pure code over catalog IDs, the same for every setup. No model judges the plan.
- **Chat validity:** each chat passes the read-back check before any design sees it.

## Measurements and analysis

| Measure | What it is |
|---|---|
| Plan satisfaction (primary) | Share of live requirements the final plan satisfies |
| Per-chat recall | Share of live requirements recalled correctly before each next chat, averaged per run |
| First failure | Share of violated requirements in each category, per setup |
| Stale kept | Retracted or superseded requirements still stated as current in the final store |
| Invalid plans | Plans that break catalog rules (for example an empty time slot) |
| Cost | Dollars per step, from the call ledger |

Differences are reported with counts. With 15 trips, gaps of a few points between the three note-keeping designs are not reliable; the log's gap and the recall trends are.

## Hypotheses against outcomes

Hypotheses and thresholds were written before the main run. Results are the Sonnet planner, all 210 main runs.

| Hypothesis | Supported if | Outcome |
|---|---|---|
| H1: designs fail in different places | The most common first failure differs for at least 3 of the 4 designs | **Not supported as written:** only two kinds dominate, not retrieved (log, Mem0-style) and never captured (MemGPT-style, memory tool, mostly distrust) |
| H2: the log fails at retrieval | "Not retrieved" is at least 60% of the log's failures | **Supported:** 53 of 53 |
| H3: consolidation loses requirements after capture | "Lost later" is at least 20 points larger for Mem0-style than for the log | **Not supported:** Mem0-style had no "lost later"; only the memory tool lost a few (3) |
| H4: shared memory causes cross-user loss | At least half of Mem0-style's "lost later" cases come from a non-owner's chat | **Not seen as deletion.** It showed up as designs refusing other users' relayed changes, and keeping a departed user's requests |
| H5: longer trips lose more | Satisfaction at 10 chats at least 15 points below 3 chats for every memory design | **Not on plans** (every design within 6 points). **Yes on recall** for the log (−39) and Mem0-style (−21); MemGPT-style and the memory tool lost about 5 |
| H6: revisions are fragile | Revised requirements violated at least 1.5× as often as unrevised, pooled | **Supported:** 13% vs 7%; relayed changes 17% (18/104) vs own 8% (8/96). Driven by MemGPT-style (26% vs 2%) |
| H7: the planner is not the bottleneck | "Not applied" under 20% of failures, oracle at least 90% | **Supported:** 13 of 118 (11%), oracle 100%, Haiku planner within 1–2 points |

Of the credences: the log failing at retrieval (60%), "not applied" under 20% (75%), long context beating every memory design at 10 chats (50%) and revised requirements being lost more (55%) came true. Three distinct failure places (70%) and Mem0-style losing most after capture (65%) did not.

## Results

All 210 main runs finished (15 trips × 7 setups × 2 reps), plus 12 runs of the real Mem0 library.

| Setup | Plan | Recall | Plan, Haiku planner | Violated | Main first failure |
|---|---|---|---|---|---|
| Log | 86% | 56% | 86% | 53 / 394 | Not retrieved (53) |
| Mem0-style | 97% | 92% | 96% | 15 / 394 | Not retrieved (11) |
| MemGPT-style | 95% | 92% | 94% | 21 / 394 | Never captured (15) |
| Memory tool | 93% | 92% | 92% | 29 / 394 | Never captured (18) |
| Long context | 100% | 98% | 99% | 2 / 394 | Not applied (2) |
| Oracle | 100% | 100% | 100% | 0 / 394 | – |
| No memory | 48% | 1% | 49% | 198 / 394 | – |

By trip length (plan / recall, %):

| Setup | 3 chats | 6 chats | 10 chats |
|---|---|---|---|
| Log | 84 / 73 | 87 / 42 | 87 / 34 |
| Mem0-style | 100 / 99 | 95 / 92 | 96 / 78 |
| MemGPT-style | 96 / 93 | 96 / 93 | 93 / 88 |
| Memory tool | 97 / 93 | 92 / 93 | 91 / 89 |
| Long context | 100 / 99 | 99 / 98 | 100 / 98 |

The plan can stay high while recall falls, because many requirements are met by luck (a random restaurant often has a vegan option) and the plan only needs the final set. No memory still scores 48% on plans for the same reason.

Where it died (first failure of each violated requirement):

| Setup | Never captured | Lost later | Not retrieved | Not applied |
|---|---|---|---|---|
| Log | 0 | 0 | 53 | 0 |
| Mem0-style | 0 | 0 | 11 | 4 |
| MemGPT-style | 15 | 1 | 0 | 5 |
| Memory tool | 18 | 3 | 4 | 4 |

**Stored but distrusted.** A hand check of all 24 "never captured" cases in the first 160 runs found only 4 real misses. 19 were in memory but marked as unverified, usually a change relayed by another traveler, for example "Jordan relayed that Felix now wants one cycling activity… Do NOT add cycling unless Felix confirms directly." The 4 real misses were all the memory tool, in chats where it spent its edits compressing old notes. So for MemGPT-style and the memory tool, the main failure is a policy choice about secondhand changes, not forgetting.

**Outdated requests kept:** Mem0-style in 9 of 30 runs, MemGPT-style 6, memory tool 2, Mem0 library 1 of 12, log 0. Most were requests from the traveler who left the trip.

**Invalid plans:** 9, all an empty time slot (MemGPT-style 5, Mem0-style 2, Mem0 library 1, long context 1).

**Real Mem0 library.** The open-source mem0ai 2.2.1 ran on trips t01–t12, 1 rep, with the same model, embeddings, chats, planner and budget.

| Same 12 trips | Mem0 library 2.2.1 | Mem0-style (paper design) |
|---|---|---|
| Plan | 90% | 98% |
| Recall (per-run average) | 87% | 94% |
| Recall (pooled over every check) | 75% | 90% |
| Plan at 3 / 6 / 10 chats | 94 / 88 / 85 | 100 / 96 / 98 |
| Memories after 10 chats | 151–157 (~7,000 tokens) | 73–86 (~1,800 tokens) |

The library is add-only: one extraction call per chat, then inserts with hash dedup. The paper's add/update/delete step is not part of it. Its store grows about 4 times larger, keeps old and new versions side by side ("budget $220" and "budget now $140, down from $220"), and loses more at search: 12 of its 16 misses were not retrieved. In one shared group memory it also wrote "User" instead of a name in 52% of memories. Full comparison: [data/runs/main/mem0_real_comparison.md](data/runs/main/mem0_real_comparison.md).

## Updates

- **Losses are rarely forgetting.** Only 4 of 118 misses were erased after capture. Most were not found or not used.
- **Add-only stores lose at search.** Both add-only designs (the log and the real Mem0 library) lost requirements as the store outgrew the budget. The note-keeping designs stayed small and accurate.
- **Secondhand changes are a policy question.** MemGPT-style and the memory tool often held a relayed change as unconfirmed and kept the old rule. That may be the right policy for an account, but it should be deliberate.
- **Recall falls before the final task shows it.** The log's recall fell 39 points from 3 to 10 chats while its plan score barely moved.
- **Changes from the plan:** chats are written by Haiku (small talk and requirement exchanges spliced together), not Sonnet; search uses EmbeddingGemma 2, not OpenAI embeddings; the per-chat recall check, the "conflicted" label and the real Mem0 check were added; two reps replace temperature 0; no batching; the trip generator never has a traveler ask for something dropped in the same chat; no bootstrap intervals yet.

## Construct validity

The trace measures where requirements were lost because each label is checked against a saved state. A hand check of 114 judgments, made by reading saved files (`data/runs/main/hand_check.json`):

| Check | Agreement |
|---|---|
| Snapshot labels (30 sampled) | 27 / 30 (90%) |
| Recall failures (40 sampled, 10 per design) | 32 / 40 (80%); log 10 / 10, others 7–8 / 10 |
| Recall "current" labels (20 sampled) | 20 / 20, no false credit |

The recall grader misses some correct answers in long lists and is inconsistent on hedged wording ("if it fits"), so true recall for the three note-keeping designs is probably 2–3 points higher than shown. The log's numbers are accurate.

The main threat is the chats: synthetic, scripted, and heavy on relayed changes (41% of later chats change a requirement), which pushes the "stored but distrusted" behavior hard.

## Novelty and related work

The parts are familiar: multi-session memory benchmarks such as [MemoryArena](https://arxiv.org/abs/2602.16313), and memory designs such as [Mem0](https://arxiv.org/abs/2504.19413), MemGPT/Letta and Claude's memory tool.

What's new here:

- Tracing each lost requirement to the step where it was lost, from saved snapshots, instead of scoring only the final answer.
- Memory shared by a group, with relayed changes and dropouts, where most studies use one user.
- "Stored but distrusted" as its own failure: 19 of 24 checked "never captured" cases.
- A same-condition check showing the current open-source Mem0 library is add-only and scores below the design in its own paper.

## Cost and feasibility

The study cost about **$9.85** in Claude calls. EmbeddingGemma 2 runs locally at no cost.

| Part | Cost |
|---|---|
| Pilots (three rounds, including a 10-chat pilot) | ~$1.70 |
| Main chats (95, with read-back checks) | ~$0.63 |
| Main runs (210) | ~$7.02 |
| Real Mem0 check (12 runs) | ~$0.45 |

Planning with Sonnet was the largest single step (about $3.70). Models: Haiku 5.5 writes chats, does all memory work, labels snapshots and grades recall; Sonnet 5.5 plans; Haiku 5.5 replans as the contrast arm.

## Ethics

All travelers are synthetic. Some requirements are health-like (allergies, wheelchair use, a bad knee), a reminder that shared memory can surface one user's sensitive facts to another user of the same account. That is a design question for account-level memory, beyond accuracy. No keys or credentials are in this repository.

## Limits and next steps

**Limits.** One fictional city, synthetic Haiku-written chats, 15 trips with 2 reps (real Mem0: 1 rep on 12 trips), and re-implemented designs apart from the Mem0 check. Memory is written once per chat, not mid-chat, and used only at planning time and in the recall check, never to answer inside a chat, so the assistant can't ask a clarifying question. The 1,500-token budget shapes the results: with no limit, every chat in full got 99.5%. Recall grading has a known false-miss rate.

**Next.**

- An owner-aware write policy (who may change whose requirement), tested against the distrust failures found here.
- The same trips at a larger memory budget, to see where each design catches up.
- A closed-loop version where a simulated traveler chats live with an assistant that uses each design's memory, so memory shapes the conversation.

## Appendix A: Procedure

1. `build/catalog.py` writes the seeded catalog. `build/trips.py` writes each trip's chat scripts and its live requirement list after every chat, and checks feasibility with a solver.
2. `build/sessions.py` writes each chat with Haiku (small talk plus spliced requirement exchanges) and runs the read-back check.
3. `build/run.py` feeds the chats in order to each design (`build/systems/`), saves a store snapshot after every chat, runs the recall check before every next chat (`build/recall.py`), builds the planner's memory text, and asks Sonnet for a plan as JSON of catalog IDs (`build/planner.py`).
4. `build/grade.py` checks the plan against the live requirements. `build/autopsy.py` labels snapshots and assigns first failures.
5. `build/report.py` writes the tables and figures; `posts/make_figures.py` builds the essay figures.

## Appendix B: Decision rules

- **Chat inclusion:** a chat must pass the Haiku read-back check (every scripted requirement clearly stated, no added conditions, nothing undercut, the abandoned idea clearly dropped, no he/she for travelers) within 6 tries, or the build stops.
- **Feasibility:** every trip's final live requirement list has at least one valid plan, checked by a solver before any run.
- **First failure:** exactly one per violated requirement, the first of never captured, lost later, not retrieved, not applied.
- **Budget:** every memory design's planner text is at most 1,500 tokens by the token-counting endpoint.
- **Cost cap:** a run stops before any call once its `--max-dollars` cap is spent.

## Appendix C: Recipe, shared account memory

A short spec of what this study suggests for memory shared by several users of one account.

**Use it when** several people talk to one agent separately and expect it to remember what each of them asked for.

**Components**

1. A note store that updates and deletes, not one that only appends: extract short facts after each chat, and for each new fact decide to add it, update an old one, delete one, or do nothing.
2. An owner on every note: who asked for it, so a departed user's requests can be removed and changes can be checked.
3. A written rule for secondhand changes: when user B reports a change for user A, either apply it, or hold it as unconfirmed and ask A the next time they show up.

**Measure** recall along the way (before each new conversation, can the agent list what still applies?), not only whether the final task worked.

**If the history fits in the prompt, send it all.** Every chat in full got 99.5% here. Use a memory system once the history is too long or too costly to send every time.

## Reproduce

Credentials come from the SDK's normal lookup: `ant auth login` (or set `ANTHROPIC_API_KEY`).
Shared search is BM25 plus EmbeddingGemma 2 (`google/embeddinggemma-2`, run locally, free), merged
by reciprocal rank fusion. `MEMORY_SEARCH=openai` uses `text-embedding-3-small` as in study 02
(needs `OPENAI_API_KEY`); `MEMORY_SEARCH=bm25` uses BM25 alone.

```bash
uv sync
uv run python -m build.catalog                 # free: seeded catalog
uv run python -m build.trips pilot             # free: one 6-session trip + ground truth
AUTOPSY_DRY=1 uv run python -m build.sessions pilot   # free dry run with a scripted fake model
AUTOPSY_DRY=1 uv run python -m build.run pilot
AUTOPSY_DRY=1 uv run python -m build.report pilot     # outputs in data/dry/

uv run python -m build.sessions pilot          # real: Haiku writes 6 chats and checks them
uv run python -m build.run pilot --max-dollars 1.5 --haiku-planner
uv run python -m build.report pilot            # summary.md, where_it_died.png, timeline.png
uv run python -m build.run main --estimate     # main-run cost projected from the pilot ledger

uv run python -m build.sessions main           # the 95 main-run chats (data/sessions_main.json)
uv run python -m build.run main --reps 2 --haiku-planner --max-dollars 8
uv run python -m build.run main --setups mem0_real --reps 1 --haiku-planner --trips t01,t02,t03,t04,t05,t06,t07,t08,t09,t10,t11,t12
uv run python -m build.report main             # data/runs/main/summary.md and figures
uv run python posts/make_figures.py            # essay figures (needs the per-run files from build.run)
```

Runs are resumable and stop before any call once `--max-dollars` is spent.

## Files

| Path | What it does |
|---|---|
| `build/catalog.py` | Seeded catalog: 12 hotels, 30 restaurants, 23 activities with checkable attributes |
| `build/constraints.py` | 13 constraint types: sampling, wording, revisions, the code grader, a feasibility solver |
| `build/trips.py` | Session scripts and the true live constraint list after every session |
| `build/sessions.py` | Haiku writes small talk and requirement exchanges, spliced into chats; Haiku read-back check; up to 6 tries |
| `build/systems/` | `log`, `mem0`, `memgpt`, `memtool`, and the references in `refs.py` |
| `build/planner.py` | Sonnet planner: catalog in a cached system block, memory text, JSON plan of catalog IDs |
| `build/grade.py` | Satisfaction and plan validity, pure code |
| `build/autopsy.py` | Snapshot labels (Haiku) and first-failure assignment |
| `build/report.py` | Summary tables, cost by step, figures |
| `build/fake.py` | Scripted fake client for dry runs (plumbing only) |
| `build/recall.py` | Per-chat recall check before each next chat |
| `build/systems/mem0_real.py` | The real Mem0 library (mem0ai 2.2.1) as a check setup |
| `data/runs/main/` | Summary, ledger, hand-check, figures, Mem0 comparison (per-run files are not committed) |
| `posts/` | The essay (POST.md), its figures and `make_figures.py` |
