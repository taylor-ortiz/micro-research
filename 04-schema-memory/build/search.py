"""Lightweight BM25 search with deterministic tie-breaking for overflow and Mem0 baselines."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def bm25_rank(query: str, docs: list[tuple[str, str]], k: int = 5) -> list[tuple[str, float]]:
    """Rank (doc_id, text) pairs by BM25 with deterministic ID-hash tie breaking."""
    if not docs:
        return []
    q_terms = tokenize(query)
    tokenized = [(doc_id, tokenize(text)) for doc_id, text in docs]
    n_docs = len(tokenized)
    avg_dl = sum(len(toks) for _, toks in tokenized) / max(1, n_docs)

    df: Counter[str] = Counter()
    for _, toks in tokenized:
        for term in set(toks):
            df[term] += 1

    k1, b = 1.5, 0.75
    scored: list[tuple[float, str, str]] = []
    for doc_id, toks in tokenized:
        tf = Counter(toks)
        dl = len(toks)
        score = 0.0
        for term in q_terms:
            if term not in tf:
                continue
            idf = math.log(1.0 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            num = tf[term] * (k1 + 1.0)
            den = tf[term] + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))
            score += idf * (num / den)
        tie = hashlib.sha256(doc_id.encode()).hexdigest()[:8]
        scored.append((score, tie, doc_id))

    scored.sort(key=lambda x: (-x[0], x[1]))
    return [(doc_id, round(sc, 4)) for sc, _, doc_id in scored[:k]]
