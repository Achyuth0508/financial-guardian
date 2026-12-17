"""Qdrant collections, upserts, filtered search and deletion.

Three collections, all cosine similarity with HNSW indexing:
  policies      - chunks of global policy / procedure documents
  evidence      - chunks of case and customer documents
  case_history  - one summary point per closed investigation

Point IDs are UUIDv5(document sha256, scope, chunk index): re-ingesting the
same file into the same scope overwrites the same points instead of creating
duplicates.
"""

import uuid
from dataclasses import dataclass
from functools import lru_cache

from qdrant_client import QdrantClient, models

from app.config import get_settings

COLLECTIONS = ("policies", "evidence", "case_history")
POINT_NAMESPACE = uuid.UUID("6f1c7a52-6d0e-4d8e-9a43-1f0b9c2d7e11")

# Every payload field we filter on gets an index, so filtered HNSW search
# stays fast and exact as collections grow.
PAYLOAD_INDEXES: dict[str, models.PayloadSchemaType] = {
    "document_id": models.PayloadSchemaType.INTEGER,
    "customer_id": models.PayloadSchemaType.INTEGER,
    "investigation_id": models.PayloadSchemaType.INTEGER,
    "document_type": models.PayloadSchemaType.KEYWORD,
    "access_scope": models.PayloadSchemaType.KEYWORD,
}


class VectorStoreError(RuntimeError):
    """Raised for Qdrant failures; the API maps it to a 503 instead of a crash."""


@dataclass
class Hit:
    point_id: str
    score: float
    payload: dict


def point_id(sha256: str, scope_key: str, chunk_index: int) -> str:
    return str(uuid.uuid5(POINT_NAMESPACE, f"{sha256}:{scope_key}:{chunk_index}"))


@lru_cache
def get_client() -> QdrantClient:
    return QdrantClient(url=get_settings().qdrant_url, timeout=10)


def ensure_collections(dimension: int, client: QdrantClient | None = None, prefix: str = "") -> None:
    """Create missing collections; refuse to run against a collection with a different vector size."""
    client = client or get_client()
    try:
        existing = {c.name for c in client.get_collections().collections}
        for base in COLLECTIONS:
            name = prefix + base
            if name in existing:
                size = client.get_collection(name).config.params.vectors.size  # type: ignore[union-attr]
                if size != dimension:
                    raise VectorStoreError(
                        f"Collection {name} has vector size {size}, embedding model produces {dimension}. "
                        "Re-index required (delete the collection and re-ingest)."
                    )
                continue
            client.create_collection(
                name,
                vectors_config=models.VectorParams(size=dimension, distance=models.Distance.COSINE),
                hnsw_config=models.HnswConfigDiff(m=16, ef_construct=100),
            )
            for field, schema in PAYLOAD_INDEXES.items():
                client.create_payload_index(name, field_name=field, field_schema=schema)
    except VectorStoreError:
        raise
    except Exception as e:  # network / server errors
        raise VectorStoreError(f"Qdrant unavailable: {e}") from e


class VectorStore:
    def __init__(self, client: QdrantClient | None = None, prefix: str = "") -> None:
        self.client = client or get_client()
        self.prefix = prefix  # tests use a separate prefix so they never touch demo data
        self._ensured_dim: int | None = None

    def ensure(self, dimension: int) -> None:
        """Create collections on first use (cached per store instance)."""
        if self._ensured_dim != dimension:
            ensure_collections(dimension, self.client, self.prefix)
            self._ensured_dim = dimension

    def name(self, collection: str) -> str:
        if collection not in COLLECTIONS:
            raise ValueError(f"Unknown collection {collection}")
        return self.prefix + collection

    def upsert(self, collection: str, ids: list[str], vectors: list[list[float]], payloads: list[dict]) -> None:
        try:
            self.client.upsert(
                self.name(collection),
                points=models.Batch(ids=ids, vectors=vectors, payloads=payloads),
                wait=True,
            )
        except Exception as e:
            raise VectorStoreError(f"Qdrant upsert failed: {e}") from e

    def search(self, collection: str, vector: list[float], flt: models.Filter, limit: int,
               min_score: float) -> list[Hit]:
        try:
            res = self.client.query_points(
                self.name(collection), query=vector, query_filter=flt, limit=limit,
                score_threshold=min_score, with_payload=True,
            )
        except Exception as e:
            raise VectorStoreError(f"Qdrant search failed: {e}") from e
        return [Hit(str(p.id), float(p.score), dict(p.payload or {})) for p in res.points]

    def delete_document(self, collection: str, document_id: int) -> None:
        try:
            self.client.delete(
                self.name(collection),
                points_selector=models.FilterSelector(filter=models.Filter(must=[
                    models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id)),
                ])),
                wait=True,
            )
        except Exception as e:
            raise VectorStoreError(f"Qdrant delete failed: {e}") from e

    def delete_points(self, collection: str, ids: list[str]) -> None:
        try:
            self.client.delete(self.name(collection), points_selector=models.PointIdsList(points=ids), wait=True)
        except Exception as e:
            raise VectorStoreError(f"Qdrant delete failed: {e}") from e

    def count(self, collection: str, flt: models.Filter | None = None) -> int:
        return self.client.count(self.name(collection), count_filter=flt, exact=True).count


_store_override: VectorStore | None = None
_default_store: VectorStore | None = None


def set_store(store: VectorStore | None) -> None:
    global _store_override
    _store_override = store


def get_store() -> VectorStore:
    global _default_store
    if _store_override is not None:
        store = _store_override
    else:
        if _default_store is None:
            _default_store = VectorStore()
        store = _default_store
    from app.rag.embeddings import get_embedder

    store.ensure(get_embedder().dimension)
    return store
