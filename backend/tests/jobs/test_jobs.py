import time

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.jobs.executor import recover_interrupted_jobs
from app.jobs.inprocess import InProcessJobRunner
from app.jobs.registry import register
from app.models.audit import AuditEvent
from app.models.jobs import Job, JobStatus


# Test-only handlers, registered under a "test." prefix.
@register("test.add")
def _add(payload: dict, session) -> dict:
    return {"sum": payload["a"] + payload["b"]}


@register("test.fail")
def _fail(payload: dict, session) -> dict:
    raise RuntimeError("boom")


def _wait_for(job_id, timeout: float = 10.0) -> Job:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with SessionLocal() as s:
            job = s.get(Job, job_id)
            if job.status in (JobStatus.succeeded, JobStatus.failed):
                return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


@pytest.fixture
def runner():
    r = InProcessJobRunner(SessionLocal, max_workers=2)
    yield r
    r.shutdown()


def test_successful_job_records_result_and_audit_event(runner, db):
    job = _wait_for(runner.submit("test.add", {"a": 2, "b": 3}))
    assert job.status == JobStatus.succeeded
    assert job.result == {"sum": 5}
    assert job.attempts == 1 and job.started_at and job.finished_at
    assert db.scalar(select(AuditEvent).where(AuditEvent.event_type == "job.succeeded"))


def test_failed_job_records_error(runner):
    job = _wait_for(runner.submit("test.fail", {}))
    assert job.status == JobStatus.failed
    assert "RuntimeError: boom" in job.error
    assert job.result is None


def test_unknown_job_type_is_rejected_before_persisting(runner, db):
    with pytest.raises(ValueError, match="Unknown job type"):
        runner.submit("does.not.exist", {})
    assert db.scalar(select(Job)) is None


def test_startup_recovery_marks_interrupted_jobs_failed(db):
    db.add_all([Job(job_type="test.add", payload={}, status=JobStatus.running),
                Job(job_type="test.add", payload={}, status=JobStatus.queued),
                Job(job_type="test.add", payload={}, status=JobStatus.succeeded)])
    db.commit()
    assert recover_interrupted_jobs(db) == 2
    statuses = sorted(j.status.value for j in db.scalars(select(Job)))
    assert statuses == ["failed", "failed", "succeeded"]
