"""Shared retrieval: BM25 plus an embedding model, merged by reciprocal rank
fusion (k = 60), as in study 02. Used by the log, Mem0 and MemGPT's archive.

MEMORY_SEARCH picks the embeddings:
  gemma   google/embeddinggemma-2 (Apache 2.0), text encoder only, run locally
          with sentence-transformers (default)
  openai  text-embedding-3-small, as in study 02 (needs OPENAI_API_KEY)
  bm25    no embeddings
Dry runs always use BM25 alone. OpenAI vectors are cached in data/embeddings/.
"""

import hashlib
import json
import math
import os
import re
from collections import Counter

import numpy as np

from . import config

EMBED_MODEL = "text-embedding-3-small"
EMBED_URL = "https://api.openai.com/v1/embeddings"
CACHE = config.DATA / "embeddings"
RRF_K = 60
BM25_K1, BM25_B = 1.5, 0.75
STOP = set("""a an and are as at be been but by can could did do does for from had has have he her
him his i if in into is it its just me my no not of on or our she so than that the their them then
there they this to too up us was we were what when which who will with would you your""".split())

_vectors: dict[str, np.ndarray] = {}


def _key(text):
    return hashlib.sha1(text.encode()).hexdigest()


def _load_cache():
    if _vectors or not (CACHE / "index.json").exists():
        return
    keys = json.loads((CACHE / "index.json").read_text())
    mat = np.load(CACHE / "vectors.npy")
    _vectors.update({k: mat[i] for i, k in enumerate(keys)})


def _save_cache():
    CACHE.mkdir(parents=True, exist_ok=True)
    keys = list(_vectors)
    (CACHE / "index.json").write_text(json.dumps(keys))
    np.save(CACHE / "vectors.npy", np.stack([_vectors[k] for k in keys]).astype(np.float32))


GEMMA_MODEL = "google/embeddinggemma-2"
GEMMA_PROMPTS = {"query": "SearchQuery", "document": "Document"}
_gemma = None
_gemma_cache: dict[tuple[str, str], np.ndarray] = {}


def embed_gemma(texts, kind):
    """kind: 'query' or 'document' (EmbeddingGemma uses different prompts)."""
    global _gemma
    if _gemma is None:
        from sentence_transformers import SentenceTransformer
        # Text only: drop the vision and audio encoders (about 270M parameters left).
        _gemma = SentenceTransformer(GEMMA_MODEL,
                                     config_kwargs={"vision_config": None, "audio_config": None})
    missing = [t for t in dict.fromkeys(texts) if (kind, t) not in _gemma_cache]
    if missing:
        vecs = _gemma.encode(missing, prompt_name=GEMMA_PROMPTS[kind], normalize_embeddings=True)
        for t, v in zip(missing, vecs):
            _gemma_cache[(kind, t)] = np.asarray(v, dtype=np.float32)
    return np.stack([_gemma_cache[(kind, t)] for t in texts])


def embed(texts):
    import httpx
    _load_cache()
    missing = sorted({t for t in texts if _key(t) not in _vectors})
    key = os.environ.get("OPENAI_API_KEY", "proxy-injected")
    for i in range(0, len(missing), 256):
        chunk = missing[i:i + 256]
        r = httpx.post(EMBED_URL, timeout=120, headers={"Authorization": f"Bearer {key}"},
                       json={"model": EMBED_MODEL, "input": chunk})
        r.raise_for_status()
        for t, d in zip(chunk, r.json()["data"]):
            v = np.array(d["embedding"], dtype=np.float32)
            _vectors[_key(t)] = v / np.linalg.norm(v)
    if missing:
        _save_cache()
    return np.stack([_vectors[_key(t)] for t in texts])


def _tokens(text):
    return [w for w in re.findall(r"[a-z0-9_$]+", text.lower()) if w not in STOP]


def bm25_scores(query, docs):
    toks = [_tokens(d) for d in docs]
    n = len(docs)
    avg = sum(map(len, toks)) / max(n, 1)
    df = Counter(w for t in toks for w in set(t))
    q = _tokens(query)
    out = []
    for t in toks:
        tf = Counter(t)
        s = 0.0
        for w in q:
            if w in tf:
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                s += idf * tf[w] * (BM25_K1 + 1) / (tf[w] + BM25_K1 * (1 - BM25_B + BM25_B * len(t) / max(avg, 1)))
        out.append(s)
    return np.array(out)


def _ranks(scores):
    s = np.round(scores, 9)
    return np.array([int((s > x).sum()) + 1 for x in s])


def rank(query, docs):
    """Indices of docs, best first. Ties break by a hash of the text, never by position."""
    if not docs:
        return []
    fused = 1 / (RRF_K + _ranks(bm25_scores(query, docs)))
    if not config.DRY and config.SEARCH_MODE in ("gemma", "openai"):
        if config.SEARCH_MODE == "gemma":
            cos = embed_gemma(docs, "document") @ embed_gemma([query], "query")[0]
        else:
            cos = embed(docs) @ embed([query])[0]
        fused = fused + 1 / (RRF_K + _ranks(cos))
    return sorted(range(len(docs)), key=lambda i: (-fused[i], _key(docs[i])))


def top_k(query, docs, k):
    return rank(query, docs)[:k]


def pack(query, docs, budget_chars, keep_order=True):
    """Take docs best-first until the character budget is full. Returns the chosen
    indices, in original (chronological) order when keep_order, so rank never sets
    the order the planner reads them in."""
    chosen, used = [], 0
    for i in rank(query, docs):
        cost = len(docs[i]) + 1
        if used + cost > budget_chars:
            continue
        chosen.append(i)
        used += cost
    return sorted(chosen) if keep_order else chosen
