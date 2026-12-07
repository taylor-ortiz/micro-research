"""The real Mem0 open-source library (mem0ai), as a check on our Mem0-style version.

Same conditions as every other system: Haiku for its model calls (through our ledger,
so the spending cap and cost log apply), EmbeddingGemma 2 for its embeddings, the same
1,500-token planner budget, and one shared memory for the whole group (user_id "group"),
which is how account-level memory would use it.

Everything else is Mem0's own: its extraction prompt, its storage (local Qdrant), its
dedup and its search. Note that Mem0 2.x is add-only: it extracts new memories and links
them to related old ones, but no longer updates or deletes (the paper's ADD/UPDATE/DELETE
loop is what our "mem0" setup copies).
"""

import os
import tempfile
import uuid

os.environ.setdefault("MEM0_TELEMETRY", "False")

from .. import config, llm, search  # noqa: E402
from .base import BUDGET_CHARS, MemorySystem  # noqa: E402

USER = "group"


class LedgerLLM:
    """Mem0 LLM provider that routes every call through build.llm (ledger + cap)."""

    def __init__(self, config_obj=None):
        self.config = config_obj

    def generate_response(self, messages, response_format=None, tools=None, tool_choice="auto", **kw):
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system") or None
        rest = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]
        if response_format:
            system = (system or "") + "\n\nRespond with a single JSON object only, no prose and no code fences."
        r = llm.create("mem0real_extract", config.MEMORY_MODEL, rest, system=system,
                       effort=config.MEMORY_EFFORT, max_tokens=8000)
        return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")


class GemmaEmbedder:
    """Mem0 embedder backed by the study's shared embedding function."""

    def __init__(self):
        self.config = None

    def embed(self, text, memory_action=None):
        return self.embed_batch([text], memory_action)[0]

    def embed_batch(self, texts, memory_action="add"):
        kind = "query" if memory_action == "search" else "document"
        if config.DRY or config.SEARCH_MODE != "gemma":
            return [_hash_vec(t) for t in texts]
        return [list(map(float, v)) for v in search.embed_gemma(list(texts), kind)]


def _hash_vec(text, dims=768):
    """Deterministic stand-in vector for dry runs and non-gemma modes."""
    import hashlib
    import math
    v = [0.0] * dims
    for w in text.lower().split():
        h = int(hashlib.md5(w.encode()).hexdigest(), 16)
        v[h % dims] += 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class Mem0Real(MemorySystem):
    name = "mem0_real"

    def __init__(self, trip):
        super().__init__(trip)
        from mem0 import Memory
        self._dir = tempfile.mkdtemp(prefix="mem0real_")
        self.m = Memory.from_config({
            "vector_store": {"provider": "qdrant", "config": {
                "collection_name": f"c{uuid.uuid4().hex[:12]}", "embedding_model_dims": 768,
                "path": os.path.join(self._dir, "qdrant"), "on_disk": True}},
            "embedder": {"provider": "openai", "config": {"api_key": "unused", "embedding_dims": 768}},   # replaced below
            "llm": {"provider": "anthropic", "config": {"model": config.MEMORY_MODEL, "api_key": "unused"}},
            "history_db_path": os.path.join(self._dir, "history.db"),
        })
        self.m.llm = LedgerLLM()
        self.m.embedding_model = GemmaEmbedder()

    def write(self, sess):
        msgs = []
        for t in sess["turns"]:
            if t["speaker"] == "traveler":
                msgs.append({"role": "user", "content": f"{sess['traveler']}: {t['text']}", "name": sess["traveler"]})
            else:
                msgs.append({"role": "assistant", "content": t["text"]})
        before = {m["id"] for m in self._all()}
        self.m.add(msgs, user_id=USER)
        for m in self._all():
            if m["id"] not in before:
                self.log(sess, "ADD", text=m["memory"])

    def _all(self):
        res = self.m.get_all(filters={"user_id": USER}, top_k=1000)
        items = res.get("results", res) if isinstance(res, dict) else res
        return sorted(items, key=lambda m: m.get("created_at") or "")

    def state(self):
        return {"memories": [{"id": m["id"], "text": m["memory"]} for m in self._all()]}

    def snapshot_text(self):
        return "\n".join(f"- {m['memory']}" for m in self._all())

    def context(self, query, budget=BUDGET_CHARS):
        res = self.m.search(query, filters={"user_id": USER}, top_k=200, threshold=0.0)
        hits = res.get("results", res) if isinstance(res, dict) else res
        out, used = [], 0
        for h in hits:   # Mem0's own ranking, packed until the budget is full
            line = f"- {h['memory']}"
            if budget is not None and used + len(line) + 1 > budget:
                continue
            out.append(line)
            used += len(line) + 1
        return "\n".join(out)
