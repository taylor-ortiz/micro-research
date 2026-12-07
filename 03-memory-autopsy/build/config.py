"""Shared settings for study 03 (memory failure autopsy).

Credentials come from the SDK's normal lookup (`ant auth login` or
ANTHROPIC_API_KEY). No keys are read from or written to this repository.
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

MEMORY_MODEL = "claude-haiku-5-5"     # every memory write, extraction and update decision
PLANNER_MODEL = "claude-sonnet-5-5"   # writes the final itinerary
ALT_PLANNER_MODEL = "claude-haiku-5-5"  # optional planner contrast arm
WRITER_MODEL = "claude-haiku-5-5"     # renders session scripts into chats (Sonnet in the first pilot; Haiku for cost)
CHECK_MODEL = "claude-haiku-5-5"      # read-back check and snapshot labels
AUDIT_MODEL = "claude-sonnet-5-5"     # re-labels a random 10% of snapshots

MEMORY_EFFORT = "low"
PLANNER_EFFORT = "medium"

# $ per million tokens (input, output), standard rate. Cache reads are 10% of
# input, cache writes 125%. Batches are 50% off.
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00),
          "claude-opus-5-5": (4.00, 20.00)}

# Memory budgets. Write-time caps and first-pass packing use characters at the
# ratio measured in the pilot (about 2.7 per token). The planner's memory text is
# then counted with the token-counting endpoint and shrunk until it fits.
CHARS_PER_TOKEN = 2.7
PLANNER_MEMORY_TOKENS = 1500
MEMGPT_CORE_TOKENS = 800
MEMTOOL_DIR_TOKENS = 1500

MEMGPT_MAX_ROUNDS = 8
MEMTOOL_MAX_ROUNDS = 10
MEM0_SIMILAR_K = 5

# Trip design.
TRIP_DAYS = 3
TRIP_LENGTHS = {3: 5, 6: 5, 10: 5}    # sessions per trip: number of trips
PILOT_LENGTH = 6
REVISION_RATE = 0.30                  # share of later sessions that revise an earlier constraint
SEED = 3

RECALL_QUESTION = ("Before the next chat: what has the group asked for so far that still applies? "
                   "List every current trip requirement (hotel, restaurants, activities, timing) and who asked.")

PLANNING_REQUEST = ("Please put together the final 3-day itinerary for the whole group: "
                    "one hotel, and for each day a morning activity, lunch, an afternoon "
                    "activity and dinner. Fill every slot unless someone asked to keep it free.")

# Shared search: BM25 + embeddings with reciprocal rank fusion, as in study 02.
# MEMORY_SEARCH = gemma (EmbeddingGemma 2, local, default), openai
# (text-embedding-3-small, as in study 02) or bm25 (no embeddings).
SEARCH_MODE = os.environ.get("MEMORY_SEARCH", "gemma")
MIN_CHAT_WORDS = 1200

# Dry runs use a scripted fake model: no network, no cost. They test plumbing only.
DRY = os.environ.get("AUTOPSY_DRY") == "1"
# Generated chats, runs and reports go here; dry runs never touch real outputs.
OUT = DATA / "dry" if DRY else DATA
