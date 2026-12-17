"""Access-scoped semantic retrieval.

The Qdrant filter is always constructed here from the authenticated user and
an investigation the caller has ALREADY authorized; it is never taken from the
request. Every hit is then re-checked against PostgreSQL (document not
deleted, chunk still present), so a stale vector can never leak text.
"""

from dataclasses import dataclass

from qdrant_client import models
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.auth import User
from app.models.cases import Investigation
from app.models.documents import Document, DocumentChunk
from app.rag.embeddings import get_embedder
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


def _hydrate(session: Session, hits, prefix: str = "S") -> list[Passage]:
    if not hits:
        return []
    by_point = {h.point_id: h for h in hits}
    rows = session.execute(
        select(DocumentChunk, Document).join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.point_id.in_(list(by_point)), Document.deleted_at.is_(None), Document.status == "indexed")
    ).all()
    found = {c.point_id: (c, d) for c, d in rows}
    out: list[Passage] = []
    for h in hits:  # keep Qdrant's score order
        if h.point_id not in found:
            continue  # stale vector: document deleted or re-indexed
        c, d = found[h.point_id]
        out.append(Passage(
            source_id=f"{prefix}{len(out) + 1}", chunk_id=c.id, document_id=d.id, document_uuid=d.doc_uuid,
            title=d.title, document_type=d.document_type, page_number=c.page_number, section=c.section,
            text=c.text, score=round(h.score, 4), injection_suspected=c.injection_suspected,
            investigation_id=d.investigation_id,
        ))
    return out


def search(session: Session, collection: str, query: str, flt: models.Filter | None, limit: int = 6,
           min_score: float | None = None, prefix: str = "S") -> list[Passage]:
    query = query.strip()
    if not query:
        return []
    threshold = get_settings().retrieval_min_score if min_score is None else min_score
    vec = get_embedder().embed_query(query)
    hits = get_store().search(collection, vec, flt or models.Filter(), limit, threshold)
    return _hydrate(session, hits, prefix)


def search_policies(session: Session, query: str, limit: int = 6, min_score: float | None = None,
                    document_types: list[str] | None = None) -> list[Passage]:
    return search(session, "policies", query, policy_filter(document_types), limit, min_score, prefix="P")


def search_case_evidence(session: Session, inv: Investigation, query: str, limit: int = 6,
                         min_score: float | None = None) -> list[Passage]:
    return search(session, "evidence", query, case_evidence_filter(inv), limit, min_score, prefix="E")
