"""Customers, counterparties, transactions and ML scoring records.

All records are synthetic. `is_injected_anomaly` / `anomaly_pattern` are
ground-truth labels that exist ONLY because our generator injected the
patterns; real transaction data would never carry them. They are used for
model evaluation and are never shown to the model as features.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    external_ref: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    segment: Mapped[str] = mapped_column(String(30), nullable=False)  # retail | small_business | corporate
    country: Mapped[str] = mapped_column(String(2), nullable=False)
    risk_rating: Mapped[str] = mapped_column(String(10), nullable=False)  # low | medium | high
    onboarded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    profile: Mapped["CustomerProfile"] = relationship(back_populates="customer", uselist=False)


class CustomerProfile(Base):
    __tablename__ = "customer_profiles"

    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), primary_key=True)
    occupation: Mapped[str | None] = mapped_column(String(80))
    expected_monthly_volume: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    expected_monthly_txn_count: Mapped[int | None] = mapped_column(Integer)
    # Required KYC fields that are missing, e.g. ["occupation", "source_of_funds"].
    missing_fields: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    customer: Mapped[Customer] = relationship(back_populates="profile")


class Counterparty(Base):
    __tablename__ = "counterparties"

    id: Mapped[int] = mapped_column(primary_key=True)
    external_ref: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    country: Mapped[str | None] = mapped_column(String(2))
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="business")
    on_synthetic_watchlist: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    watchlist_reason: Mapped[str | None] = mapped_column(String(200))


class IngestionBatch(Base):
    __tablename__ = "ingestion_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accepted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)  # first N row errors
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_customer_ts", "customer_id", "ts"),
        Index("ix_transactions_ts", "ts"),
        Index("ix_transactions_amount", "amount"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    external_id: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), nullable=False)
    counterparty_id: Mapped[int] = mapped_column(ForeignKey("counterparties.id"), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    direction: Mapped[str] = mapped_column(String(6), nullable=False)  # debit | credit
    channel: Mapped[str] = mapped_column(String(10), nullable=False)  # card | wire | ach | cash
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("ingestion_batches.id"), index=True)
    is_injected_anomaly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    anomaly_pattern: Mapped[str | None] = mapped_column(String(40))

    customer: Mapped[Customer] = relationship(lazy="raise")
    counterparty: Mapped[Counterparty] = relationship(lazy="joined")


class ModelRun(Base):
    __tablename__ = "model_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    model_type: Mapped[str] = mapped_column(String(40), nullable=False)  # isolation_forest
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    params: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)  # real eval output only
    feature_names: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    dataset_hash: Mapped[str | None] = mapped_column(String(64))
    mlflow_run_id: Mapped[str | None] = mapped_column(String(64))
    artifact_path: Mapped[str] = mapped_column(String(300), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    trained_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TransactionScore(Base):
    """Output of one model run for one transaction. Kept separate from rule
    results: an anomaly score is a measure of statistical rarity, not risk."""

    __tablename__ = "transaction_scores"

    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), primary_key=True
    )
    model_run_id: Mapped[int] = mapped_column(ForeignKey("model_runs.id"), primary_key=True)
    anomaly_score: Mapped[float] = mapped_column(Float, nullable=False)  # higher = rarer
    score_percentile: Mapped[float] = mapped_column(Float, nullable=False)  # within this run's scored set
    is_anomaly: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    features: Mapped[dict] = mapped_column(JSONB, nullable=False)
    explanation: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
