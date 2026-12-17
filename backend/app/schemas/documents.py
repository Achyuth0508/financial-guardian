from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    doc_uuid: str
    title: str
    original_filename: str
    document_type: str
    source: str
    mime_type: str
    size_bytes: int
    sha256: str
    access_scope: str
    status: str
    verification_status: str
    page_count: int | None
    chunk_count: int | None
    injection_flags: list[str]
    error: str | None
    uploaded_at: datetime
    processed_at: datetime | None
    retention_until: date | None
    deleted_at: datetime | None
    deletion_reason: str | None
    uploaded_by_name: str | None = None
    case_ref: str | None = None
    customer_ref: str | None = None
    policy_code: str | None = None


class ChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    chunk_index: int
    page_number: int | None
    section: str | None
    text: str
    injection_suspected: bool


class DocumentDetail(DocumentOut):
    chunks: list[ChunkOut]
    deletion_blocked_reason: str | None = None


class PassageOut(BaseModel):
    source_id: str
    chunk_id: int
    document_uuid: str
    title: str
    document_type: str
    page_number: int | None
    section: str | None
    text: str
    score: float
    injection_suspected: bool
    match: str = "semantic"
    keyword_coverage: float = 0.0
    case_ref: str | None = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    case_ref: str | None = Field(default=None, max_length=20)
    limit: int = Field(default=8, ge=1, le=20)


class DeleteRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


class VerifyRequest(BaseModel):
    status: str = Field(pattern="^(verified|rejected)$")
    note: str = Field(min_length=3, max_length=1000)


class AskRequest(BaseModel):
    question: str = Field(min_length=5, max_length=600)
