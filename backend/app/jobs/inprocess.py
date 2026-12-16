"""MVP JobRunner: runs jobs on a thread pool inside the API process.

Chosen over FastAPI's BackgroundTasks because BackgroundTasks is tied to a
request/response object; a thread pool can be called from anywhere (routers,
startup, other jobs) and implements the same JobRunner contract a real queue
would. Limitation: jobs do not survive a process restart (see
recover_interrupted_jobs) and do not scale beyond one API instance.
"""

import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor

from sqlalchemy.orm import Session

from app.jobs.executor import execute_job
from app.jobs.registry import is_registered
from app.models.jobs import Job, JobStatus


class InProcessJobRunner:
    def __init__(self, session_factory: Callable[[], Session], max_workers: int = 2) -> None:
        self._session_factory = session_factory
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="fg-job")
        self.futures: dict[uuid.UUID, Future] = {}

    def submit(self, job_type: str, payload: dict, created_by: int | None = None) -> uuid.UUID:
        if not is_registered(job_type):
            raise ValueError(f"Unknown job type: {job_type}")
        with self._session_factory() as session:
            job = Job(job_type=job_type, payload=payload, created_by=created_by, status=JobStatus.queued)
            session.add(job)
            session.commit()
            job_id = job.id
        future = self._pool.submit(execute_job, job_id, self._session_factory)
        self.futures[job_id] = future
        future.add_done_callback(lambda _f: self.futures.pop(job_id, None))
        return job_id

    def shutdown(self) -> None:
        self._pool.shutdown(wait=True, cancel_futures=False)
