"""Documents, their text chunks, evidence links and policy metadata.

PostgreSQL is the source of truth for documents and chunk text (citations are
validated against it). Qdrant holds one vector per chunk plus a payload copy
of the metadata needed for filtered retrieval.
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.auth import User
from app.models.base import Base

DOCUMENT_TYPES = (
    "policy", "procedure", "transaction_report", "customer_verification", "investigation_evidence",
)
# Where a document is visible:
#   global        - every user with documents:read (policies, procedures)
#   customer      - anyone who can view a case for that customer
#   investigation - only users who can view that investigation
ACCESS_SCOPES = ("global", "customer", "investigation")


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_sha256", "sha256"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    doc_uuid: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    document_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(30), nullable=False)  # upload | seed | system
    mime_type: Mapped[str] = mapped_column(String(80), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_path: Mapped[str | None] = mapped_column(String(300))
    access_scope: Mapped[str] = mapped_column(String(20), nullable=False)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    investigation_id: Mapped[int | None] = mapped_column(ForeignKey("investigations.id"), index=True)
    # uploaded -> processing -> indexed | failed ; deleted after retention/authorized deletion
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="uploaded")
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unverified")
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    page_count: Mapped[int | None] = mapped_column(Integer)
    chunk_count: Mapped[int | None] = mapped_column(Integer)
    # Prompt-injection heuristics that matched (the text is still treated as data).
    injection_flags: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retention_until: Mapped[date | None] = mapped_column(Date)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    deletion_reason: Mapped[str | None] = mapped_column(Text)

    uploader: Mapped[User | None] = relationship(foreign_keys=[uploaded_by], lazy="joined")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (UniqueConstraint("document_id", "chunk_index"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer)
    section: Mapped[str | None] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text, nullable=False)
    point_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)  # Qdrant point UUID
    injection_suspected: Mapped[bool] = mapped_column(nullable=False, default=False)


class PolicyDocument(Base):
    __tablename__ = "policy_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), unique=True, nullable=False)
    policy_code: Mapped[str] = mapped_column(String(30), nullable=False)
    version: Mapped[str] = mapped_column(String(20), nullable=False)
    effective_date: Mapped[date | None] = mapped_column(Date)
    owner: Mapped[str | None] = mapped_column(String(120))
    topic: Mapped[str] = mapped_column(String(60), nullable=False)

    document: Mapped[Document] = relationship(lazy="joined")


class EvidenceRecord(Base):
    """Links a piece of evidence (a document, optionally a specific chunk) to a case."""

    __tablename__ = "evidence_records"
    __table_args__ = (UniqueConstraint("investigation_id", "document_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id"), nullable=False, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), nullable=False, index=True)
    note: Mapped[str | None] = mapped_column(Text)
    linked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    document: Mapped[Document] = relationship(lazy="joined")


class LlmCall(Base):
    """Every call to the language model: who/why, model, token usage, latency, outcome.

    Prompts are not stored verbatim (they can contain document text); a SHA-256
    of the prompt is kept so identical calls can be correlated.
    """

    __tablename__ = "llm_calls"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    purpose: Mapped[str] = mapped_column(String(40), nullable=False)  # policy_qa | agent_plan | agent_summary
    model: Mapped[str] = mapped_column(String(60), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    investigation_id: Mapped[int | None] = mapped_column(ForeignKey("investigations.id"), index=True)
    agent_run_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    prompt_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)  # ok | error
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
