"""Import every model here so Alembic and the app see the full metadata."""

from app.models.agent import AgentReview, AgentRun, AgentStep, CitationCheckRecord
from app.models.audit import AuditEvent
from app.models.auth import Role, User
from app.models.base import Base
from app.models.cases import CaseStatus, ComplianceRule, Escalation, Investigation, ReviewerAction, RiskIndicator
from app.models.documents import Document, DocumentChunk, EvidenceRecord, LlmCall, PolicyDocument
from app.models.jobs import Job, JobStatus
from app.models.monitoring import (
    Counterparty, Customer, CustomerProfile, IngestionBatch, ModelRun, Transaction, TransactionScore,
)

__all__ = [
    "AgentReview", "AgentRun", "AgentStep", "CitationCheckRecord",
    "AuditEvent", "Base", "Document", "DocumentChunk", "EvidenceRecord", "LlmCall", "PolicyDocument", "CaseStatus", "ComplianceRule", "Counterparty", "Customer", "CustomerProfile",
    "Escalation", "IngestionBatch", "Investigation", "Job", "JobStatus", "ModelRun", "ReviewerAction",
    "RiskIndicator", "Role", "Transaction", "TransactionScore", "User",
]
