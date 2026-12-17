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
