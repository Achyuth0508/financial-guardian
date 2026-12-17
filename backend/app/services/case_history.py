"""Historical investigation context in Qdrant (`case_history` collection).

When a case is closed, a short factual summary (indicator titles, the
reviewer's recorded outcome and reason) is embedded as one point. The agent
can then retrieve *similar past cases* - context for the reviewer, never a
precedent that decides the current case.
"""

import uuid

from qdrant_client import models
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.auth import User
from app.models.cases import CaseStatus, Investigation, ReviewerAction, RiskIndicator
from app.rag.embeddings import get_embedder, get_sparse_embedder
from app.rag.store import POINT_NAMESPACE, get_store


def summary_text(db: Session, inv: Investigation) -> str:
    titles = db.scalars(select(RiskIndicator.title).where(RiskIndicator.investigation_id == inv.id).distinct()).all()
    last = db.scalar(select(ReviewerAction).where(ReviewerAction.investigation_id == inv.id,
                                                  ReviewerAction.new_status == CaseStatus.closed.value)
                     .order_by(ReviewerAction.created_at.desc()).limit(1))
    return (f"Case {inv.case_ref} ({inv.review_type}, risk {inv.risk_category}). "
            f"Indicators: {'; '.join(sorted(titles)[:12]) or 'none'}. "
            f"Outcome: {inv.outcome or 'unknown'}. "
            f"Reviewer rationale: {last.reason if last else 'not recorded'}")


def index_case(db: Session, inv: Investigation) -> bool:
    if inv.status != CaseStatus.closed:
        return False
    text = summary_text(db, inv)
    vec = get_embedder().embed_passages([text])[0]
    sparse = get_sparse_embedder().embed_passages([text])
    get_store().upsert("case_history", [str(uuid.uuid5(POINT_NAMESPACE, f"case:{inv.id}"))], [vec], sparse, [{
        "investigation_id": inv.id, "customer_id": inv.customer_id, "case_ref": inv.case_ref,
        "document_type": "case_summary", "access_scope": "case_history", "outcome": inv.outcome, "text": text,
    }])
    return True


def index_all_closed(db: Session) -> int:
    return sum(index_case(db, inv) for inv in db.scalars(select(Investigation).where(Investigation.status == CaseStatus.closed)))


def search_similar(db: Session, user: User, inv: Investigation, query: str, limit: int = 3,
                   min_score: float = 0.55) -> list[dict]:
    """Similar closed cases, excluding the current one. Users without
    cases:read_all only see history for the same customer."""
    must_not = [models.FieldCondition(key="investigation_id", match=models.MatchValue(value=inv.id))]
    must = []
    if not user.has_permission("cases:read_all"):
        must.append(models.FieldCondition(key="customer_id", match=models.MatchValue(value=inv.customer_id)))
    hits = get_store().search("case_history", get_embedder().embed_query(query),
                              models.Filter(must=must, must_not=must_not), limit, min_score)
    ids = [h.payload.get("investigation_id") for h in hits]
    # Re-check in Postgres: the case must still exist, be closed, and be viewable.
    ok = {i.id for i in db.scalars(select(Investigation).where(Investigation.id.in_(ids), Investigation.status == CaseStatus.closed))
          if user.has_permission("cases:read_all") or i.assigned_to in (None, user.id) or i.customer_id == inv.customer_id}
    return [{"case_ref": h.payload.get("case_ref"), "outcome": h.payload.get("outcome"), "summary": h.payload.get("text"),
             "score": round(h.score, 4)} for h in hits if h.payload.get("investigation_id") in ok]
