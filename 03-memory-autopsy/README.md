# 03 · Memory failure autopsy

**Status: pilot code, not yet run.** Research brief: https://claude.ai/artifact/FH7w19cRgWXfX21r3cbBEi

When a memory system loses a user's constraint across sessions, where did it die: never
written down, overwritten or deleted later, not retrieved, or retrieved and ignored? Four
architectures (append-only log, Mem0-style, MemGPT-style, Claude's memory tool) plus long
context, oracle and no-memory references, on synthetic group trips where travelers join one
per session and share one memory store.

## Reproduce the pilot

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

## Notes

- Temperature can't be set on current Claude models, so the pilot runs each setup twice to measure noise.
- Memory budgets are packed by characters (4 per token); the planner's memory text is re-counted with the token-counting endpoint and logged.
- No refusal fallback is configured: a fallback would silently change the planner model, which this study holds fixed. Refusals are logged.
- Before the main run: move planning and session writing to the Message Batches API (50% off); the pilot uses direct calls.
