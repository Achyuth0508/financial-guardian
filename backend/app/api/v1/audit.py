from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.verify import verify_chain
from app.db import get_db
from app.models.audit import AuditEvent
from app.models.auth import User
from app.schemas.common import AuditPage, AuditVerificationOut
from app.security.deps import require_permission

router = APIRouter(prefix="/audit", tags=["audit"])

AuditReader = Annotated[User, Depends(require_permission("audit:read"))]

LIMITATIONS = (
    "Detects modification, deletion, insertion or reordering of events within the chain. "
    "Does not detect removal of the newest events or a full chain rewrite by a database owner; "
    "that requires anchoring the head hash outside this database."
)


@router.get("/events", response_model=AuditPage)
def list_events(
    db: Annotated[Session, Depends(get_db)],
    _user: AuditReader,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    before_id: int | None = None,
) -> AuditPage:
    """Newest first, keyset-paginated with ?before_id=."""
    q = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)
    if before_id is not None:
        q = q.where(AuditEvent.id < before_id)
    items = db.scalars(q).all()
    return AuditPage(items=items, next_before_id=items[-1].id if len(items) == limit else None)


@router.get("/verify", response_model=AuditVerificationOut)
def verify(db: Annotated[Session, Depends(get_db)], _user: AuditReader) -> AuditVerificationOut:
    r = verify_chain(db)
    return AuditVerificationOut(**r.__dict__, limitations=LIMITATIONS)
