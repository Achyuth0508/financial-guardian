"""The background job contract.

Routers depend only on JobRunner.submit(). Handlers depend only on
(payload, session). Neither knows HOW the job is executed, so the in-process
runner used in the MVP can later be swapped for a persistent queue (RQ,
Celery, or a Postgres `SELECT ... FOR UPDATE SKIP LOCKED` worker) by writing
one new JobRunner class plus a worker entry point that calls execute_job().
"""

import uuid
from typing import Protocol


class JobRunner(Protocol):
    def submit(self, job_type: str, payload: dict, created_by: int | None = None) -> uuid.UUID:
        """Persist a queued job row and arrange for it to run. Returns the job id."""
        ...

    def shutdown(self) -> None: ...
