from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from sqlalchemy import and_, exists, func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.auth import User
from app.models.cases import RiskIndicator
from app.models.monitoring import Counterparty, Customer, IngestionBatch, ModelRun, Transaction, TransactionScore
from app.schemas.cases import BatchOut, Page, TransactionOut
from app.security.deps import require_permission
from app.services.ingestion import MAX_CSV_BYTES, IngestionError, ingest_transactions_csv
from app.services.views import transactions_out

router = APIRouter(prefix="/transactions", tags=["transactions"])
DB = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(require_permission("cases:read"))]

SORTS = {"ts_desc": Transaction.ts.desc(), "ts_asc": Transaction.ts.asc(),
         "amount_desc": Transaction.amount.desc(), "amount_asc": Transaction.amount.asc()}


@router.get("", response_model=Page[TransactionOut])
def list_transactions(
    db: DB, _user: Reader,
    customer_ref: Annotated[str | None, Query(max_length=20)] = None,
    min_amount: float | None = None, max_amount: float | None = None,
    date_from: datetime | None = None, date_to: datetime | None = None,
    category: Annotated[str | None, Query(max_length=40)] = None,
    channel: Annotated[str | None, Query(max_length=10)] = None,
    flagged: Literal["any", "ml", "rule", "either"] = "any",
    sort: Literal["ts_desc", "ts_asc", "amount_desc", "amount_asc"] = "ts_desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> Page[TransactionOut]:
    conds = []
    if customer_ref:
        conds.append(Transaction.customer_id == select(Customer.id).where(Customer.external_ref == customer_ref).scalar_subquery())
    if min_amount is not None:
        conds.append(Transaction.amount >= min_amount)
    if max_amount is not None:
        conds.append(Transaction.amount <= max_amount)
    if date_from:
        conds.append(Transaction.ts >= date_from)
    if date_to:
        conds.append(Transaction.ts <= date_to)
    if category:
        conds.append(Transaction.category == category)
    if channel:
        conds.append(Transaction.channel == channel)
    active = select(ModelRun.id).where(ModelRun.is_active).scalar_subquery()
    ml_flag = exists().where(TransactionScore.transaction_id == Transaction.id,
                             TransactionScore.model_run_id == active, TransactionScore.is_anomaly)
    rule_flag = exists().where(RiskIndicator.transaction_id == Transaction.id, RiskIndicator.source == "rule")
    if flagged == "ml":
        conds.append(ml_flag)
    elif flagged == "rule":
        conds.append(rule_flag)
    elif flagged == "either":
        conds.append(ml_flag | rule_flag)
    where = and_(*conds) if conds else True
    total = db.scalar(select(func.count()).select_from(Transaction).where(where)) or 0
    q = select(Transaction).where(where).order_by(SORTS[sort], Transaction.id).offset((page - 1) * page_size).limit(page_size)
    return Page(items=transactions_out(db, q), total=total, page=page, page_size=page_size)


@router.get("/facets")
def facets(db: DB, _user: Reader) -> dict:
    return {
        "categories": sorted(db.scalars(select(Transaction.category).distinct())),
        "channels": sorted(db.scalars(select(Transaction.channel).distinct())),
        "date_range": [x.isoformat() if x else None for x in db.execute(
            select(func.min(Transaction.ts), func.max(Transaction.ts))).one()],
        "total": db.scalar(select(func.count()).select_from(Transaction)),
        "customers": db.scalar(select(func.count()).select_from(Customer)),
        "watchlist_counterparties": db.scalar(select(func.count()).select_from(Counterparty).where(Counterparty.on_synthetic_watchlist)),
    }


@router.post("/upload", response_model=BatchOut)
async def upload(file: UploadFile, db: DB,
                 user: Annotated[User, Depends(require_permission("documents:write"))]) -> IngestionBatch:
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(415, "Only .csv files are accepted")
    content = await file.read(MAX_CSV_BYTES + 1)
    try:
        batch = ingest_transactions_csv(db, content, file.filename or "upload.csv", user.id)
    except IngestionError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from None
    db.commit()
    return batch


@router.get("/batches", response_model=list[BatchOut])
def batches(db: DB, _user: Reader) -> list[IngestionBatch]:
    return list(db.scalars(select(IngestionBatch).order_by(IngestionBatch.id.desc()).limit(20)))
