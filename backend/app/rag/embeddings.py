"""Local text embeddings with FastEmbed (ONNX runtime, no API key, no data leaves the host).

BGE models are trained with different handling for queries and passages, so
callers must use embed_query() for questions and embed_passages() for document
chunks. The vector dimension is measured from the loaded model, never assumed.
"""

import threading
from collections.abc import Sequence
from functools import lru_cache
from typing import Protocol

from app.config import get_settings


class Embedder(Protocol):
    model_name: str
    dimension: int

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class FastEmbedEmbedder:
    def __init__(self, model_name: str) -> None:
        from fastembed import TextEmbedding  # heavy import, only when actually used

        self.model_name = model_name
        self._model = TextEmbedding(model_name)
        self._lock = threading.Lock()  # ONNX session is shared across job threads
        self.dimension = len(self.embed_query("dimension probe"))

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        with self._lock:
            return [v.tolist() for v in self._model.passage_embed(list(texts))]

    def embed_query(self, text: str) -> list[float]:
        with self._lock:
            return next(iter(self._model.query_embed(text))).tolist()


class SparseEmbedder(Protocol):
    model_name: str

    def embed_passages(self, texts: Sequence[str]) -> list[tuple[list[int], list[float]]]: ...
    def embed_query(self, text: str) -> tuple[list[int], list[float]]: ...


class FastEmbedBM25:
    """BM25 term weights as a sparse vector. Qdrant applies IDF at query time
    (collection configured with Modifier.IDF), so this captures exact keyword
    matches that dense embeddings blur."""

    def __init__(self, model_name: str = "Qdrant/bm25") -> None:
        from fastembed import SparseTextEmbedding

        self.model_name = model_name
        self._model = SparseTextEmbedding(model_name)
        self._lock = threading.Lock()

    def embed_passages(self, texts: Sequence[str]) -> list[tuple[list[int], list[float]]]:
        with self._lock:
            return [(e.indices.tolist(), e.values.tolist()) for e in self._model.passage_embed(list(texts))]

    def embed_query(self, text: str) -> tuple[list[int], list[float]]:
        with self._lock:
            e = next(iter(self._model.query_embed(text)))
        return e.indices.tolist(), [float(v) for v in e.values]


_override: Embedder | None = None
_sparse_override: SparseEmbedder | None = None


def set_embedder(embedder: Embedder | None, sparse: SparseEmbedder | None = None) -> None:
    """Test hook: replace the embedders (e.g. with deterministic fakes)."""
    global _override, _sparse_override
    _override, _sparse_override = embedder, sparse
    _default.cache_clear()


@lru_cache
def _default() -> Embedder:
    return FastEmbedEmbedder(get_settings().embedding_model)


def get_embedder() -> Embedder:
    return _override or _default()


@lru_cache
def _default_sparse() -> SparseEmbedder:
    return FastEmbedBM25()


def get_sparse_embedder() -> SparseEmbedder:
    return _sparse_override or _default_sparse()
