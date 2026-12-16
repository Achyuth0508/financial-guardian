"""Maps job_type strings to handler functions.

A handler is a plain function: (payload: dict, session: Session) -> dict.
It must not import FastAPI, so it can run in any worker process. It should
raise an exception on failure; the executor records the error.
"""

from collections.abc import Callable

from sqlalchemy.orm import Session

JobHandler = Callable[[dict, Session], dict]

_HANDLERS: dict[str, JobHandler] = {}


def register(job_type: str) -> Callable[[JobHandler], JobHandler]:
    def decorator(fn: JobHandler) -> JobHandler:
        if job_type in _HANDLERS and _HANDLERS[job_type] is not fn:
            raise ValueError(f"Job type already registered: {job_type}")
        _HANDLERS[job_type] = fn
        return fn

    return decorator


def get_handler(job_type: str) -> JobHandler:
    try:
        return _HANDLERS[job_type]
    except KeyError:
        raise ValueError(f"Unknown job type: {job_type}") from None


def is_registered(job_type: str) -> bool:
    return job_type in _HANDLERS
