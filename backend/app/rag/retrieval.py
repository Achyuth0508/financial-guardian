"""Access-scoped semantic retrieval.

Hybrid retrieval: Qdrant is queried twice with the same access filter -
dense vectors (meaning) and sparse BM25 vectors (exact terms) - and the two
ranked lists are merged with Reciprocal Rank Fusion. A passage is returned
only if it passes the relevance gate: cosine similarity >= the configured
threshold, OR it contains most of the query's content words. Each passage
reports which test it passed, so relevance is explainable.

The Qdrant filter is always constructed here from the authenticated user and
an investigation the caller has ALREADY authorized; it is never taken from the
request. Every hit is then re-checked against PostgreSQL (document not
deleted, chunk still present), so a stale vector can never leak text.
"""

import re
from dataclasses import dataclass, field

from qdrant_client import models
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.auth import User
from app.models.cases import Investigation
from app.models.documents import Document, DocumentChunk
from app.rag.embeddings import get_embedder, get_sparse_embedder
from app.rag.store import get_store


@dataclass
class Passage:
    source_id: str          # S1, S2... label shown to the LLM and the reviewer
    chunk_id: int
    document_id: int
    document_uuid: str
    title: str
    document_type: str
    page_number: int | None
    section: str | None
    text: str
    score: float
    injection_suspected: bool
    investigation_id: int | None = None
    match: str = "semantic"          # semantic | keyword | both
    keyword_coverage: float = 0.0    # share of the query's content words found in the passage

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _eq(key: str, value) -> models.FieldCondition:
    return models.FieldCondition(key=key, match=models.MatchValue(value=value))


def policy_filter(document_types: list[str] | None = None) -> models.Filter:
    must: list = [_eq("access_scope", "global")]
    if document_types:
        must.append(models.FieldCondition(key="document_type", match=models.MatchAny(any=document_types)))
    return models.Filter(must=must)


def case_evidence_filter(inv: Investigation) -> models.Filter:
    """Evidence attached to this case, plus documents filed at the customer level."""
    return models.Filter(should=[
        _eq("investigation_id", inv.id),
        models.Filter(must=[_eq("access_scope", "customer"), _eq("customer_id", inv.customer_id)]),
    ])


def visible_evidence_filter(session: Session, user: User) -> models.Filter | None:
    """Evidence search across cases. None means 'no restriction' (cases:read_all)."""
    if user.has_permission("cases:read_all"):
        return None
    rows = session.execute(select(Investigation.id, Investigation.customer_id).where(
        or_(Investigation.assigned_to.is_(None), Investigation.assigned_to == user.id))).all()
    inv_ids = [r[0] for r in rows] or [-1]
    cust_ids = sorted({r[1] for r in rows}) or [-1]
    return models.Filter(should=[
        models.FieldCondition(key="investigation_id", match=models.MatchAny(any=inv_ids)),
        models.Filter(must=[_eq("access_scope", "customer"),
                            models.FieldCondition(key="customer_id", match=models.MatchAny(any=cust_ids))]),
    ])


_STOP = set("""a an and are as at be by can do does for from has have how i if in is it its may must of on or our
should so than that the their there these this to was we what when where which who why will with within without you
your about any all also into not no only per under up""".split())
RRF_K = 60
KEYWORD_MIN_COVERAGE = 0.6


def content_terms(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 3 and w not in _STOP}


def keyword_coverage(query: str, text: str) -> float:
    q = content_terms(query)
    if not q:
        return 0.0
    words = content_terms(text)
    # prefix match tolerates simple inflection (payment/payments, review/reviewed)
    hit = sum(1 for t in q if t in words or any(w.startswith(t[:5]) for w in words if len(t) >= 5))
    return hit / len(q)


@dataclass
class _Cand:
    point_id: str
    payload: dict
    dense: float = 0.0
    rrf: float = 0.0
    ranks: dict = field(default_factory=dict)


def _hydrate(session: Session, cands: list[_Cand], query: str, threshold: float, limit: int,
             prefix: str = "S") -> list[Passage]:
    if not cands:
        return []
    rows = session.execute(
        select(DocumentChunk, Document).join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.point_id.in_([c.point_id for c in cands]), Document.deleted_at.is_(None),
               Document.status == "indexed")
    ).all()
    found = {c.point_id: (c, d) for c, d in rows}
    out: list[Passage] = []
    for cand in cands:  # already in fused (RRF) order
        if cand.point_id not in found:
            continue  # stale vector: document deleted or re-indexed
        c, d = found[cand.point_id]
        cov = keyword_coverage(query, c.text)
        semantic_ok, keyword_ok = cand.dense >= threshold, cov >= KEYWORD_MIN_COVERAGE
        if not (semantic_ok or keyword_ok):
            continue  # relevance gate
        out.append(Passage(
            source_id=f"{prefix}{len(out) + 1}", chunk_id=c.id, document_id=d.id, document_uuid=d.doc_uuid,
            title=d.title, document_type=d.document_type, page_number=c.page_number, section=c.section,
            text=c.text, score=round(cand.dense, 4), injection_suspected=c.injection_suspected,
            investigation_id=d.investigation_id,
            match="both" if semantic_ok and keyword_ok else "semantic" if semantic_ok else "keyword",
            keyword_coverage=round(cov, 2),
        ))
        if len(out) >= limit:
            break
    return out


def search(session: Session, collection: str, query: str, flt: models.Filter | None, limit: int = 6,
           min_score: float | None = None, prefix: str = "S") -> list[Passage]:
    query = query.strip()
    if not query:
        return []
    threshold = get_settings().retrieval_min_score if min_score is None else min_score
    store, flt = get_store(), flt or models.Filter()
    pool = max(limit * 4, 20)
    dense_hits = store.search(collection, get_embedder().embed_query(query), flt, pool, 0.0)
    sparse_hits = store.search_sparse(collection, get_sparse_embedder().embed_query(query), flt, pool)

    cands: dict[str, _Cand] = {}
    for name, hits in (("dense", dense_hits), ("sparse", sparse_hits)):
        for rank, h in enumerate(hits):
            c = cands.setdefault(h.point_id, _Cand(h.point_id, h.payload))
            c.rrf += 1.0 / (RRF_K + rank + 1)
            c.ranks[name] = rank + 1
            if name == "dense":
                c.dense = h.score
    # Points found only by keyword still need their cosine score for the gate/display.
    missing = [pid for pid, c in cands.items() if "dense" not in c.ranks]
    if missing:
        extra = store.search(collection, get_embedder().embed_query(query),
                             models.Filter(must=[flt, models.HasIdCondition(has_id=missing)]), len(missing), 0.0)
        for h in extra:
            cands[h.point_id].dense = h.score
    ordered = sorted(cands.values(), key=lambda c: c.rrf, reverse=True)
    return _hydrate(session, ordered, query, threshold, limit, prefix)


def search_policies(session: Session, query: str, limit: int = 6, min_score: float | None = None,
                    document_types: list[str] | None = None) -> list[Passage]:
    return search(session, "policies", query, policy_filter(document_types), limit, min_score, prefix="P")


def search_case_evidence(session: Session, inv: Investigation, query: str, limit: int = 6,
                         min_score: float | None = None) -> list[Passage]:
    return search(session, "evidence", query, case_evidence_filter(inv), limit, min_score, prefix="E")
