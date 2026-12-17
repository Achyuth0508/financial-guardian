"""Document lifecycle: upload -> extract -> clean -> chunk -> scan -> embed -> Qdrant -> indexed; and deletion.

Ingestion runs as a background job (documents.ingest). Upload only validates,
stores the file under a server-generated name and creates the DB row.
"""

import hashlib
import os
import re
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.audit.writer import append_event
from app.config import get_settings
from app.models.auth import User
from app.models.cases import CaseStatus, Investigation
from app.models.documents import DOCUMENT_TYPES, Document, DocumentChunk, EvidenceRecord
from app.rag import injection
from app.rag.chunking import chunk_pages
from app.rag.embeddings import get_embedder, get_sparse_embedder
from app.rag.extraction import ExtractionError, detect_type, extract_pages
from app.rag.store import get_store, point_id

GLOBAL_TYPES = {"policy", "procedure"}


class DocumentError(ValueError):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def collection_for(doc: Document) -> str:
    return "policies" if doc.access_scope == "global" else "evidence"


def scope_key(doc: Document) -> str:
    if doc.access_scope == "investigation":
        return f"inv:{doc.investigation_id}"
    if doc.access_scope == "customer":
        return f"cust:{doc.customer_id}"
    return "global"


def _safe_title(name: str) -> str:
    base = os.path.basename(name).rsplit(".", 1)[0]
    return re.sub(r"[^\w .,()\-]", "_", base)[:200] or "document"


def create_document(
    session: Session, *, user: User | None, filename: str, data: bytes, document_type: str,
    investigation: Investigation | None = None, customer_id: int | None = None,
    title: str | None = None, source: str = "upload",
) -> Document:
    """Validate and store an uploaded file. Caller commits and then submits the ingest job."""
    settings = get_settings()
    if document_type not in DOCUMENT_TYPES:
        raise DocumentError(f"Unknown document type: {document_type}")
    if not data:
        raise DocumentError("File is empty.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise DocumentError(f"File exceeds {settings.max_upload_mb} MB.", 413)
    try:
        ext, mime = detect_type(filename, data[:2048])
    except ExtractionError as e:
        raise DocumentError(str(e), 415) from e

    if document_type in GLOBAL_TYPES:
        if investigation is not None:
            raise DocumentError("Policies and procedures are global; they cannot be attached to a case.")
        scope = "global"
    elif investigation is not None:
        scope, customer_id = "investigation", investigation.customer_id
    elif customer_id is not None:
        scope = "customer"
    else:
        raise DocumentError("Case documents must be linked to an investigation or a customer.")

    sha = hashlib.sha256(data).hexdigest()
    dup = session.scalar(select(Document).where(
        Document.sha256 == sha, Document.deleted_at.is_(None), Document.access_scope == scope,
        Document.investigation_id.is_(None) if investigation is None else Document.investigation_id == investigation.id,
        Document.customer_id.is_(None) if customer_id is None else Document.customer_id == customer_id,
    ))
    if dup is not None:
        raise DocumentError(f"An identical file is already stored in this scope (document {dup.doc_uuid}).", 409)

    doc_uuid = str(uuid.uuid4())
    rel_path = os.path.join("documents", f"{doc_uuid}{ext}")  # never the user's filename
    abs_path = os.path.join(settings.storage_dir, rel_path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    with open(abs_path, "wb") as f:
        f.write(data)

    doc = Document(
        doc_uuid=doc_uuid, title=(title or _safe_title(filename))[:200], original_filename=os.path.basename(filename)[:255],
        document_type=document_type, source=source, mime_type=mime, size_bytes=len(data), sha256=sha,
        storage_path=rel_path, access_scope=scope, customer_id=customer_id,
        investigation_id=investigation.id if investigation else None, status="uploaded",
        uploaded_by=user.id if user else None,
        retention_until=date.today() + timedelta(days=settings.document_retention_days),
    )
    session.add(doc)
    session.flush()
    if investigation is not None:
        session.add(EvidenceRecord(investigation_id=investigation.id, document_id=doc.id, linked_by=doc.uploaded_by,
                                   note="Uploaded to case"))
    append_event(session, event_type="document.uploaded", entity_type="document", entity_id=doc.doc_uuid,
                 actor_id=doc.uploaded_by, payload={"title": doc.title, "type": document_type, "scope": scope,
                                                     "sha256": sha, "size_bytes": len(data),
                                                     "investigation_id": doc.investigation_id})
    return doc


def process_document(session: Session, document_id: int) -> dict:
    """The ingestion pipeline. Idempotent: re-running replaces the document's chunks and points."""
    doc = session.get(Document, document_id)
    if doc is None or doc.deleted_at is not None:
        raise DocumentError("Document not found", 404)
    doc.status, doc.error = "processing", None
    session.commit()
    try:
        with open(os.path.join(get_settings().storage_dir, doc.storage_path or ""), "rb") as f:
            data = f.read()
        ext = "." + (doc.storage_path or "").rsplit(".", 1)[-1]
        pages = extract_pages(data, ext)
        chunks = chunk_pages(pages)
        if not chunks:
            raise ExtractionError("No text found in document.")

        flags_by_chunk = [injection.scan(c.text) for c in chunks]
        doc_flags = sorted({f for fl in flags_by_chunk for f in fl})

        embedder = get_embedder()
        vectors = embedder.embed_passages([c.text for c in chunks])
        sparse = get_sparse_embedder().embed_passages([c.text for c in chunks])
        key = scope_key(doc)
        ids = [point_id(doc.sha256, key, c.index) for c in chunks]
        payloads = [{
            "document_id": doc.id, "document_uuid": doc.doc_uuid, "chunk_index": c.index,
            "customer_id": doc.customer_id, "investigation_id": doc.investigation_id,
            "document_type": doc.document_type, "page_number": c.page_number, "section": c.section,
            "source_name": doc.title, "access_scope": doc.access_scope,
            "injection_suspected": bool(flags_by_chunk[c.index]), "text": c.text,
            "embedding_model": embedder.model_name,
        } for c in chunks]

        store = get_store()
        store.delete_document(collection_for(doc), doc.id)  # replace any previous version
        store.upsert(collection_for(doc), ids, vectors, sparse, payloads)

        session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))
        session.add_all([DocumentChunk(document_id=doc.id, chunk_index=c.index, page_number=c.page_number,
                                       section=c.section, text=c.text, point_id=pid,
                                       injection_suspected=bool(flags_by_chunk[c.index]))
                         for c, pid in zip(chunks, ids, strict=True)])
        doc.status, doc.page_count, doc.chunk_count = "indexed", len(pages), len(chunks)
        doc.injection_flags = doc_flags
        doc.processed_at = datetime.now(UTC)
        append_event(session, event_type="document.indexed", entity_type="document", entity_id=doc.doc_uuid,
                     payload={"chunks": len(chunks), "pages": len(pages), "collection": collection_for(doc),
                              "embedding_model": embedder.model_name, "injection_flags": doc_flags})
        session.commit()
        return {"document_id": doc.id, "chunks": len(chunks), "pages": len(pages), "injection_flags": doc_flags}
    except Exception as e:
        session.rollback()
        doc = session.get(Document, document_id)
        assert doc is not None
        doc.status = "failed"
        doc.error = str(e)[:1000] if isinstance(e, ExtractionError | DocumentError) else f"Processing failed: {type(e).__name__}"
        append_event(session, event_type="document.failed", entity_type="document", entity_id=doc.doc_uuid,
                     payload={"error": doc.error})
        session.commit()
        raise


def deletion_block_reason(session: Session, doc: Document, user: User) -> str | None:
    """Retention / authorization rules for deletion. Returns why deletion is refused, or None."""
    if doc.deleted_at is not None:
        return "Document already deleted."
    if doc.access_scope == "global":
        if not user.has_permission("admin:manage"):
            return "Only administrators can delete policies and procedures."
        return None
    if not user.has_permission("documents:write"):
        return "Missing permission: documents:write"
    if doc.uploaded_by != user.id and not user.has_permission("cases:read_all"):
        return "Only the uploader or a senior reviewer/administrator can delete this document."
    held = session.scalar(select(Investigation.case_ref).join(EvidenceRecord, EvidenceRecord.investigation_id == Investigation.id)
                          .where(EvidenceRecord.document_id == doc.id, Investigation.status == CaseStatus.escalated).limit(1))
    if held:
        return f"Retention hold: linked to escalated case {held}."
    closed = session.scalar(select(Investigation.case_ref).join(EvidenceRecord, EvidenceRecord.investigation_id == Investigation.id)
                            .where(EvidenceRecord.document_id == doc.id, Investigation.status == CaseStatus.closed).limit(1))
    if closed and (doc.retention_until is None or doc.retention_until > date.today()) and not user.has_permission("admin:manage"):
        return f"Retention period: evidence for closed case {closed} is kept until {doc.retention_until}."
    return None


def delete_document(session: Session, doc: Document, user: User | None, reason: str, *, system: bool = False) -> None:
    """Remove vectors, chunk text and the stored file; keep the metadata row as a tombstone for audit."""
    get_store().delete_document(collection_for(doc), doc.id)
    session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))
    if doc.storage_path:
        try:
            os.remove(os.path.join(get_settings().storage_dir, doc.storage_path))
        except FileNotFoundError:
            pass
    doc.status, doc.storage_path = "deleted", None
    doc.deleted_at, doc.deleted_by, doc.deletion_reason = datetime.now(UTC), (user.id if user else None), reason
    append_event(session, event_type="document.deleted", entity_type="document", entity_id=doc.doc_uuid,
                 actor_id=user.id if user else None,
                 payload={"reason": reason, "title": doc.title, "sha256": doc.sha256, "system": system})


def purge_expired(session: Session) -> dict:
    """Retention job: delete non-global documents past retention_until that are not on hold."""
    today = date.today()
    docs = session.scalars(select(Document).where(
        Document.deleted_at.is_(None), Document.access_scope != "global", Document.retention_until < today)).all()
    purged, held = 0, 0
    for doc in docs:
        hold = session.scalar(select(Investigation.id).join(EvidenceRecord, EvidenceRecord.investigation_id == Investigation.id)
                              .where(EvidenceRecord.document_id == doc.id, Investigation.status != CaseStatus.closed).limit(1))
        if hold:
            held += 1
            continue
        delete_document(session, doc, None, f"Retention period ended {doc.retention_until}", system=True)
        purged += 1
    session.commit()
    return {"purged": purged, "held_by_open_cases": held}
