"""Runner-independent job execution. Any JobRunner (in-process or a future
queue worker) calls execute_job() to run one job and record the outcome."""

import logging
import traceback
import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.audit.writer import append_event
from app.jobs.registry import get_handler
from app.models.jobs import Job, JobStatus

log = logging.getLogger(__name__)


def execute_job(job_id: uuid.UUID, session_factory: Callable[[], Session]) -> None:
    with session_factory() as session:
        job = session.get(Job, job_id)
        if job is None or job.status != JobStatus.queued:
            return
        job.status = JobStatus.running
        job.started_at = datetime.now(UTC)
        job.attempts += 1
        session.commit()
        job_type, payload = job.job_type, dict(job.payload)

    # The handler gets its own session so a failure there cannot leave the
    # status-tracking session in a broken state.
    try:
        with session_factory() as work_session:
            result = get_handler(job_type)(payload, work_session)
            work_session.commit()
        status, error = JobStatus.succeeded, None
    except Exception as exc:  # noqa: BLE001 - we record any failure on the job row
        log.exception("Job %s (%s) failed", job_id, job_type)
        result, status = None, JobStatus.failed
        error = f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=5)}"

    with session_factory() as session:
        job = session.get(Job, job_id)
        assert job is not None
        job.status = status
        job.result = result
        job.error = error
        job.finished_at = datetime.now(UTC)
        append_event(
            session,
            event_type=f"job.{status.value}",
            entity_type="job",
            entity_id=str(job_id),
            actor_id=job.created_by,
            payload={"job_type": job_type},
        )
        session.commit()


def recover_interrupted_jobs(session: Session) -> int:
    """Called at startup. The in-process runner loses running jobs when the
    process stops; mark them failed so the UI shows the truth instead of a
    job stuck in 'running' forever."""
    res = session.execute(
        update(Job)
        .where(Job.status.in_([JobStatus.running, JobStatus.queued]))
        .values(
            status=JobStatus.failed,
            error="Interrupted: the API process restarted before the job finished.",
            finished_at=datetime.now(UTC),
        )
        .returning(Job.id)
    )
    job_ids = [str(i) for i in res.scalars().all()]
    count = len(job_ids)
    if job_ids:
        # AI runs executed by those jobs would otherwise stay "running" forever.
        from app.models.agent import AgentRun

        session.execute(update(AgentRun).where(AgentRun.job_id.in_(job_ids),
                                               AgentRun.status.in_(["queued", "running"]))
                        .values(status="failed", error="Interrupted: the API process restarted before the run finished.",
                                finished_at=datetime.now(UTC)))
    if count:
        append_event(
            session,
            event_type="job.recovered_as_failed",
            entity_type="system",
            entity_id="jobs",
            payload={"count": count},
        )
    session.commit()
    return count
