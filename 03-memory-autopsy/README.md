# 03 · Tracing loss in shared agent memory

Research brief, Dec 2026. The essay is [posts/POST.md](posts/POST.md). Code and data are in this folder; see [Reproduce](#reproduce) and [Files](#files) at the end.

## Summary

**Most of what shared agent memory lost was saved. It just wasn't found, or wasn't used.** When a memory system missed a requirement a group had told it, the loss was traced to one step: never saved, erased later, saved but not found by search, or found but not acted on. Only 4 of 118 misses (across the four main designs) came from something being saved and then erased.

**Research question:** when several people share one agent memory across many separate chats, which memory designs keep requirements up to date, find them when they matter, and lose the least, and where does each one lose things?

| Design | Final plan: requirements met | Recall before each chat | Main way it lost things |
|---|---|---|---|
| Save everything (log + search) | 86% | 56% | Not found: 53 of 53 misses |
| Mem0 (paper design: add, update, delete) | 97% | 92% | Not found |
| MemGPT-style (core notes + searchable archive) | 95% | 92% | Not used: kept the old rule when a change was passed on secondhand |
| Memory tool (agent-edited note files) | 93% | 92% | Not used, plus a few never saved or erased |
| Mem0 library 2.2.1 (12 trips, 1 run) | 90% | 87% | Not found: its add-only store grew about 4x |
| Every chat in full (no memory limit) | 100% | 98% | |
| No memory | 48% | 1% | |

All 15 trips, 2 runs each, 1,500-token memory budget for every design except "every chat in full". Recall is the summary.py metric (mean share correct per check, averaged over runs).

## Findings

- **Saving everything was worst, and got worse with length.** On 10-chat trips its recall fell from 67% after the first chat to 26% after the ninth: about 20,000 tokens stored, 1,500 shown to the planner.
- **Updating notes worked best.** The Mem0-paper design missed about 4 in 100 requirements and never missed a changed one.
- **Changes passed on by someone else were the weak spot.** Across the four designs, passed-on changes were missed 17% of the time (18/104) against 8% (8/96) for people's own changes. Most of it was MemGPT-style, which missed 11 of 26 passed-on changes: it saved them as unconfirmed and kept the old rule. This did not grow with trip length.
- **The open-source Mem0 library (2.2.1) is add-only.** Its documentation describes single-pass, add-only extraction; the [Mem0 paper](https://arxiv.org/abs/2504.19413)'s update step is not part of it. After 10 chats it held about 154 memories against about 80 for the paper design, kept old and new versions side by side, and wrote "User" instead of a name in 52% of memories (one shared group memory). It missed about 3 times as many requirements on the same trips, mostly not found.
- **Dropouts left stale requests** in 9 of 30 Mem0-paper runs, 6 MemGPT-style, 2 memory tool, 1 of 12 Mem0 library, 0 save everything.

## Method

15 synthetic group trips to one fictional city (five each with 3, 6 and 10 chats). Each chat is one traveler alone with the assistant, about 1,200–1,400 words written by Claude Haiku from a script, with two or three requirements; 41% of later chats change an earlier requirement, sometimes on someone else's behalf, and every 10-chat trip has a dropout. Every design read the same chats in order, used Claude Haiku for memory work, and had the same 1,500-token budget. After every chat the memory was saved and each requirement labeled current, outdated or missing; before every next chat the design was asked what the group still needed. A Claude Sonnet planner then built a 3-day plan from a fixed catalog, graded by code (a Haiku planner was run as a check and scored nearly the same). 114 automatic labels and grades were hand-checked (`data/runs/main/hand_check.json`): memory labels about 90% right, recall grader about 80% on failures. Total cost about $9.85.

## Limits

- Synthetic chats, one task (trip planning).
- The designs are re-implementations from published descriptions; only Mem0 was checked against the real library (one run, 12 trips, with Claude Haiku and EmbeddingGemma instead of its defaults). MemGPT-style was not compared with Letta.
- 15 trips: gaps of a few points between the note-keeping designs are not reliable.
- The 1,500-token memory budget shapes the results; with no limit, every chat in full got 99.5%.
- Memory never shaped the assistant's replies mid-chat.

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

uv run python -m build.sessions pilot          # real: Sonnet writes 6 chats, Haiku checks them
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
| `build/sessions.py` | Sonnet renders scripts into chats; Haiku read-back check; up to 3 tries |
| `build/systems/` | `log`, `mem0`, `memgpt`, `memtool`, and the references in `refs.py` |
| `build/planner.py` | Sonnet planner: catalog in a cached system block, memory text, JSON plan of catalog IDs |
| `build/grade.py` | Satisfaction and plan validity, pure code |
| `build/autopsy.py` | Snapshot labels (Haiku) and first-failure assignment |
| `build/report.py` | Summary table, cost by step, both figures |
| `build/fake.py` | Scripted fake client for dry runs (plumbing only) |
| `build/recall.py` | Per-chat recall check before each next chat |
| `build/systems/mem0_real.py` | The real Mem0 library (mem0ai 2.2.1) as a check setup |
| `data/runs/main/` | Summary, ledger, hand-check, figures, Mem0 comparison (per-run files are not committed) |
| `posts/` | The essay (POST.md), its figures and `make_figures.py` |

## Notes

- Temperature can't be set on current Claude models, so the pilot runs each setup twice to measure noise.
- Memory budgets are packed by characters (4 per token); the planner's memory text is re-counted with the token-counting endpoint and logged.
- No refusal fallback is configured: a fallback would silently change the planner model, which this study holds fixed. Refusals are logged.
- Before the main run: move planning and session writing to the Message Batches API (50% off); the pilot uses direct calls.
