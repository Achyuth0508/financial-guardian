"""Agent run trace: every node, tool call, LLM call and citation check is persisted,
so a reviewer can inspect exactly what the AI looked at and how its claims were checked."""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.auth import User
from app.models.base import Base


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id"), nullable=False, index=True)
    started_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    job_id: Mapped[str | None] = mapped_column(String(36))
    # queued -> running -> awaiting_review (report ready, needs a human) | failed
    # awaiting_review -> reviewed (a human recorded their assessment of the AI output)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued", index=True)
    model: Mapped[str | None] = mapped_column(String(60))
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False)
    report: Mapped[dict | None] = mapped_column(JSONB)       # validated structured output
    coverage: Mapped[dict | None] = mapped_column(JSONB)     # evidence-coverage indicators (not confidence)
    guardrails: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)  # deterministic policy overrides
    tool_call_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    starter: Mapped[User] = relationship(foreign_keys=[started_by], lazy="joined")


class AgentStep(Base):
    __tablename__ = "agent_steps"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    node: Mapped[str] = mapped_column(String(40), nullable=False)        # LangGraph node name
    kind: Mapped[str] = mapped_column(String(20), nullable=False)        # node | tool | llm | guardrail
    tool_name: Mapped[str | None] = mapped_column(String(60))
    requested_by: Mapped[str | None] = mapped_column(String(10))         # llm | workflow
    args: Mapped[dict | None] = mapped_column(JSONB)
    result: Mapped[dict | None] = mapped_column(JSONB)                   # truncated for storage
    evidence_refs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(10), nullable=False)      # ok | error | rejected
    error: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CitationCheckRecord(Base):
    __tablename__ = "citation_checks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    section: Mapped[str] = mapped_column(String(30), nullable=False)     # finding | risk_indicator | policy | recommendation
    item_index: Mapped[int] = mapped_column(Integer, nullable=False)
    ref: Mapped[str] = mapped_column(String(80), nullable=False)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str] = mapped_column(String(40), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text)


class AgentReview(Base):
    """A reviewer's assessment of an AI report. Separate from (and never a substitute for)
    the case decision, which goes through the workflow service."""

    __tablename__ = "agent_reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"), nullable=False, index=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)     # useful | partially_useful | incorrect
    note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    reviewer: Mapped[User] = relationship(lazy="joined")
