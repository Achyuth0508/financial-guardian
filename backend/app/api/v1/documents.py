"""Documents, evidence search and the policy assistant."""

import os
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.v1.investigations import get_visible_case
from app.audit.writer import append_event
from app.config import get_settings
from app.db import get_db
from app.jobs.deps import JobRunnerDep
from app.models.auth import User
from app.models.cases import Investigation
from app.models.documents import DOCUMENT_TYPES, Document, DocumentChunk, EvidenceRecord, PolicyDocument
from app.models.monitoring import Customer
from app.rag import policy_qa
from app.rag.retrieval import search, search_case_evidence, visible_evidence_filter
from app.rag.store import VectorStoreError
from app.schemas.cases import Page
from app.schemas.documents import (
    AskRequest, ChunkOut, DeleteRequest, DocumentDetail, DocumentOut, PassageOut, SearchRequest, VerifyRequest,
)
from app.security.deps import require_permission
from app.security.rate_limit import enforce_llm_limit
from app.services import documents as docsvc
from app.services import workflow

router = APIRouter(tags=["documents"])
DB = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(require_permission("documents:read"))]
Writer = Annotated[User, Depends(require_permission("documents:write"))]


def can_view_document(db: Session, user: User, doc: Document) -> bool:
    if doc.access_scope == "global":
        return True
    if user.has_permission("cases:read_all"):
        return True
    if doc.access_scope == "investigation":
        inv = db.get(Investigation, doc.investigation_id)
        return inv is not None and workflow.can_view(user, inv)
    # customer scope: visible if the user can see any case for that customer
    return db.scalar(select(func.count()).select_from(Investigation).where(
        Investigation.customer_id == doc.customer_id,
        or_(Investigation.assigned_to.is_(None), Investigation.assigned_to == user.id))) > 0


def _get_doc(db: Session, user: User, doc_uuid: str) -> Document:
    doc = db.scalar(select(Document).where(Document.doc_uuid == doc_uuid))
    if doc is None or not can_view_document(db, user, doc):
        raise HTTPException(404, "Document not found")
    return doc


def _out(db: Session, docs: list[Document]) -> list[DocumentOut]:
    inv_ids = {d.investigation_id for d in docs if d.investigation_id}
    cust_ids = {d.customer_id for d in docs if d.customer_id}
    refs = dict(db.execute(select(Investigation.id, Investigation.case_ref).where(Investigation.id.in_(inv_ids))).all()) if inv_ids else {}
    custs = dict(db.execute(select(Customer.id, Customer.external_ref).where(Customer.id.in_(cust_ids))).all()) if cust_ids else {}
    codes = dict(db.execute(select(PolicyDocument.document_id, PolicyDocument.policy_code).where(
        PolicyDocument.document_id.in_([d.id for d in docs]))).all()) if docs else {}
    out = []
    for d in docs:
        o = DocumentOut.model_validate(d)
        o.uploaded_by_name = d.uploader.full_name if d.uploader else ("System seed" if d.source == "seed" else None)
        o.case_ref = refs.get(d.investigation_id)
        o.customer_ref = custs.get(d.customer_id)
        o.policy_code = codes.get(d.id)
        out.append(o)
    return out


def _vector_error(e: VectorStoreError) -> HTTPException:
    return HTTPException(503, f"Vector search is unavailable: {e}")


@router.post("/documents", response_model=DocumentOut, status_code=201)
async def upload_document(
    db: DB, user: Writer, runner: JobRunnerDep,
    file: Annotated[UploadFile, File()],
    document_type: Annotated[str, Form()],
    title: Annotated[str | None, Form(max_length=200)] = None,
    case_ref: Annotated[str | None, Form(max_length=20)] = None,
    customer_ref: Annotated[str | None, Form(max_length=20)] = None,
) -> DocumentOut:
    if document_type not in DOCUMENT_TYPES:
        raise HTTPException(422, f"document_type must be one of {', '.join(DOCUMENT_TYPES)}")
    if document_type in docsvc.GLOBAL_TYPES and not user.has_permission("admin:manage"):
        raise HTTPException(403, "Only administrators can add policies and procedures.")
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    inv = get_visible_case(db, user, case_ref) if case_ref else None
    customer_id = None
    if customer_ref and not inv:
        customer_id = db.scalar(select(Customer.id).where(Customer.external_ref == customer_ref))
        if customer_id is None:
            raise HTTPException(404, "Customer not found")
        if not user.has_permission("cases:read_all") and not db.scalar(select(func.count()).select_from(Investigation).where(
                Investigation.customer_id == customer_id,
                or_(Investigation.assigned_to.is_(None), Investigation.assigned_to == user.id))):
            raise HTTPException(404, "Customer not found")
    try:
        doc = docsvc.create_document(db, user=user, filename=file.filename or "upload", data=data,
                                     document_type=document_type, investigation=inv, customer_id=customer_id, title=title)
    except docsvc.DocumentError as e:
        raise HTTPException(e.status_code, str(e)) from None
    db.commit()
    runner.submit("documents.ingest", {"document_id": doc.id}, created_by=user.id)
    return _out(db, [doc])[0]


@router.get("/documents", response_model=Page[DocumentOut])
def list_documents(
    db: DB, user: Reader,
    q: Annotated[str | None, Query(max_length=80)] = None,
    document_type: str | None = None,
    status: str | None = None,
    case_ref: str | None = None,
    include_deleted: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[DocumentOut]:
    query = select(Document)
    if not user.has_permission("cases:read_all"):
        visible = select(Investigation.id).where(or_(Investigation.assigned_to.is_(None), Investigation.assigned_to == user.id))
        vis_cust = select(Investigation.customer_id).where(or_(Investigation.assigned_to.is_(None), Investigation.assigned_to == user.id))
        query = query.where(or_(Document.access_scope == "global",
                                Document.investigation_id.in_(visible),
                                (Document.access_scope == "customer") & Document.customer_id.in_(vis_cust)))
    if case_ref:
        inv = get_visible_case(db, user, case_ref)
        query = query.where(or_(Document.investigation_id == inv.id,
                                (Document.access_scope == "customer") & (Document.customer_id == inv.customer_id)))
    if q:
        query = query.where(or_(Document.title.ilike(f"%{q}%"), Document.original_filename.ilike(f"%{q}%")))
    if document_type:
        query = query.where(Document.document_type == document_type)
    if status:
        query = query.where(Document.status == status)
    if not include_deleted:
        query = query.where(Document.deleted_at.is_(None))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    docs = db.scalars(query.order_by(Document.uploaded_at.desc(), Document.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=_out(db, list(docs)), total=total, page=page, page_size=page_size)


@router.get("/documents/{doc_uuid}", response_model=DocumentDetail)
def get_document(db: DB, user: Reader, doc_uuid: str) -> DocumentDetail:
    doc = _get_doc(db, user, doc_uuid)
    chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc.id).order_by(DocumentChunk.chunk_index)).all()
    base = _out(db, [doc])[0]
    return DocumentDetail(**base.model_dump(), chunks=[ChunkOut.model_validate(c) for c in chunks],
                          deletion_blocked_reason=docsvc.deletion_block_reason(db, doc, user))


@router.get("/documents/{doc_uuid}/file")
def download_document(db: DB, user: Reader, doc_uuid: str) -> FileResponse:
    doc = _get_doc(db, user, doc_uuid)
    if not doc.storage_path:
        raise HTTPException(410, "The file has been deleted.")
    path = os.path.join(get_settings().storage_dir, doc.storage_path)
    if not os.path.exists(path):
        raise HTTPException(404, "File missing from storage")
    # PDFs are shown inline; text files are always served as text/plain so
    # an uploaded file can never be rendered as HTML in the app's origin.
    media = "application/pdf" if doc.mime_type == "application/pdf" else "text/plain; charset=utf-8"
    return FileResponse(path, media_type=media, filename=doc.original_filename,
                        content_disposition_type="inline",
                        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"})


@router.delete("/documents/{doc_uuid}", status_code=204)
def delete_document(db: DB, user: Reader, doc_uuid: str, body: DeleteRequest) -> None:
    doc = _get_doc(db, user, doc_uuid)
    blocked = docsvc.deletion_block_reason(db, doc, user)
    if blocked:
        raise HTTPException(409 if "hold" in blocked.lower() or "retention" in blocked.lower() else 403, blocked)
    try:
        docsvc.delete_document(db, doc, user, body.reason)
    except VectorStoreError as e:
        db.rollback()
        raise _vector_error(e) from None
    db.commit()


@router.post("/documents/{doc_uuid}/verify", response_model=DocumentOut)
def verify_document(db: DB, user: Annotated[User, Depends(require_permission("cases:review"))], doc_uuid: str,
                    body: VerifyRequest) -> DocumentOut:
    doc = _get_doc(db, user, doc_uuid)
    if doc.deleted_at is not None or doc.access_scope == "global":
        raise HTTPException(409, "Only active case documents can be verified.")
    prev = doc.verification_status
    doc.verification_status, doc.verified_by = body.status, user.id
    append_event(db, event_type="document.verification", entity_type="document", entity_id=doc.doc_uuid,
                 actor_id=user.id, payload={"from": prev, "to": body.status, "note": body.note})
    db.commit()
    return _out(db, [doc])[0]


@router.post("/documents/{doc_uuid}/reindex")
def reindex_document(db: DB, user: Annotated[User, Depends(require_permission("admin:manage"))],
                     doc_uuid: str, runner: JobRunnerDep) -> dict:
    doc = _get_doc(db, user, doc_uuid)
    if doc.deleted_at is not None:
        raise HTTPException(409, "Deleted documents cannot be re-indexed.")
    return {"job_id": str(runner.submit("documents.ingest", {"document_id": doc.id}, created_by=user.id))}


def _passages_out(db: Session, passages) -> list[PassageOut]:
    inv_ids = {p.investigation_id for p in passages if p.investigation_id}
    refs = dict(db.execute(select(Investigation.id, Investigation.case_ref).where(Investigation.id.in_(inv_ids))).all()) if inv_ids else {}
    return [PassageOut(**{k: v for k, v in p.as_dict().items() if k in PassageOut.model_fields},
                       case_ref=refs.get(p.investigation_id)) for p in passages]


@router.post("/documents/search", response_model=list[PassageOut])
def search_evidence(db: DB, user: Reader, body: SearchRequest) -> list[PassageOut]:
    """Semantic search over case evidence, restricted to what this user may see."""
    try:
        if body.case_ref:
            inv = get_visible_case(db, user, body.case_ref)
            passages = search_case_evidence(db, inv, body.query, limit=body.limit)
        else:
            passages = search(db, "evidence", body.query, visible_evidence_filter(db, user), limit=body.limit, prefix="E")
    except VectorStoreError as e:
        raise _vector_error(e) from None
    return _passages_out(db, passages)


@router.get("/investigations/{case_ref}/evidence", response_model=list[DocumentOut])
def case_evidence(db: DB, user: Reader, case_ref: str) -> list[DocumentOut]:
    inv = get_visible_case(db, user, case_ref)
    linked = select(EvidenceRecord.document_id).where(EvidenceRecord.investigation_id == inv.id)
    docs = db.scalars(select(Document).where(
        Document.deleted_at.is_(None),
        or_(Document.id.in_(linked), (Document.access_scope == "customer") & (Document.customer_id == inv.customer_id)),
    ).order_by(Document.uploaded_at.desc())).all()
    return _out(db, list(docs))


@router.get("/policies", response_model=list[DocumentOut])
def list_policies(db: DB, user: Reader) -> list[DocumentOut]:
    docs = db.scalars(select(Document).where(Document.access_scope == "global", Document.deleted_at.is_(None))
                      .order_by(Document.title)).all()
    return _out(db, list(docs))


@router.post("/policies/ask")
def ask_policy(db: DB, user: Reader, body: AskRequest) -> dict:
    enforce_llm_limit(user.id)
    try:
        result = policy_qa.answer_question(db, body.question, user.id)
    except VectorStoreError as e:
        raise _vector_error(e) from None
    append_event(db, event_type="policy.question", entity_type="policy_assistant", entity_id="ask", actor_id=user.id,
                 payload={"question": body.question, "mode": result["mode"], "answer_status": result["answer_status"],
                          "cited_chunks": [c["chunk_id"] for c in result["citations"]],
                          "rejected_citations": len(result["rejected_citations"])})
    db.commit()
    return result
