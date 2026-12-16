import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.auth import User
from app.models.jobs import Job
from app.schemas.common import JobOut
from app.security.deps import require_permission

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobOut)
def get_job(
    job_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(require_permission("jobs:read"))],
) -> Job:
    job = db.get(Job, job_id)
    # 404 (not 403) for other users' jobs, so ids can't be probed.
    if job is None or (job.created_by != user.id and not user.has_permission("cases:read_all")):
        raise HTTPException(404, "Job not found")
    return job
