from datetime import datetime
from decimal import Decimal
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class _ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserRef(_ORM):
    id: int
    full_name: str


class CustomerRef(_ORM):
    id: int
    external_ref: str
    full_name: str
    segment: str
    country: str
    risk_rating: str


class CustomerDetail(CustomerRef):
    onboarded_at: datetime
    occupation: str | None
    expected_monthly_volume: Decimal | None
    expected_monthly_txn_count: int | None
    missing_fields: list[str]


class CaseListItem(_ORM):
    id: int
    case_ref: str
    customer: CustomerRef
    review_type: str
    title: str
    status: str
    priority_score: float
    risk_category: str
    assignee: UserRef | None
    created_at: datetime
    updated_at: datetime
    indicator_count: int = 0
    sla_due_at: datetime | None = None


class TransactionOut(BaseModel):
    id: int
    external_id: str
    customer_ref: str
    counterparty_name: str
    counterparty_on_watchlist: bool
    amount: float
    currency: str
    ts: datetime
    direction: str
    channel: str
    category: str
    anomaly_score: float | None = None
    score_percentile: float | None = None
    is_anomaly: bool | None = None
    rule_ids: list[str] = []


class IndicatorOut(_ORM):
    id: int
    source: str
    rule_id: str | None
    severity: str
    title: str
    detail: str
    evidence: dict
    transaction_id: int | None
    created_at: datetime


class ActionOut(_ORM):
    id: int
    action: str
    reason: str
    notes: str | None
    outcome: str | None
    previous_status: str
    new_status: str
    created_at: datetime
    reviewer: UserRef


class EscalationOut(_ORM):
    id: int
    case_ref: str
    investigation_id: int
    customer_ref: str
    reason: str
    status: str
    due_at: datetime
    resolution: str | None
    resolved_at: datetime | None
    created_at: datetime
    raised_by: UserRef
    assignee: UserRef | None
    risk_category: str
    priority_score: float


class DailyActivity(BaseModel):
    day: str
    count: int
    total: float
    flagged: int


class CaseDetail(BaseModel):
    case: CaseListItem
    customer: CustomerDetail
    indicators: list[IndicatorOut]
    flagged_transactions: list[TransactionOut]
    activity: list[DailyActivity]
    actions: list[ActionOut]
    escalation: EscalationOut | None
    available_actions: list[str]
    outcomes: dict[str, str]
    detection_window_start: datetime | None
    detection_window_end: datetime | None


class ActionRequest(BaseModel):
    action: str = Field(max_length=40)
    reason: str = Field(min_length=3, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)
    outcome: str | None = Field(default=None, max_length=40)


class RuleOut(_ORM):
    id: str
    name: str
    description: str
    severity: str
    scope: str
    config: dict
    enabled: bool
    version: int
    updated_at: datetime


class RuleUpdate(BaseModel):
    enabled: bool | None = None
    config: dict | None = None
    reason: str = Field(min_length=3, max_length=500)


class BatchOut(_ORM):
    id: int
    filename: str
    row_count: int
    accepted_count: int
    rejected_count: int
    errors: list[dict]
    created_at: datetime


class ModelRunOut(_ORM):
    id: int
    model_type: str
    version: str
    params: dict
    metrics: dict
    feature_names: list[str]
    mlflow_run_id: str | None
    is_active: bool
    trained_at: datetime
