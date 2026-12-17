"""Deterministic stand-ins for external models, used only in tests."""

import hashlib
import math
import re


class HashEmbedder:
    """Bag-of-words hashed into a fixed-size unit vector. Texts sharing words
    get high cosine similarity, which is enough to test retrieval plumbing,
    filtering and thresholds without downloading a model."""

    model_name = "test-hash-embedder"
    dimension = 128

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dimension
        for w in re.findall(r"[a-z0-9]+", text.lower()):
            if len(w) < 3:
                continue
            h = int(hashlib.md5(w.encode()).hexdigest(), 16)
            v[h % self.dimension] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_passages(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


class HashSparse:
    """Term-frequency sparse vectors over hashed tokens (stands in for BM25)."""

    model_name = "test-hash-sparse"

    def _sp(self, text: str):
        counts: dict[int, float] = {}
        for w in re.findall(r"[a-z0-9]+", text.lower()):
            if len(w) >= 3:
                i = int(hashlib.md5(w.encode()).hexdigest(), 16) % 100_000
                counts[i] = counts.get(i, 0.0) + 1.0
        return list(counts), list(counts.values())

    def embed_passages(self, texts):
        return [self._sp(t) for t in texts]

    def embed_query(self, text):
        return self._sp(text)
