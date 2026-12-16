import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import api_router
from app.config import get_settings
from app.db import SessionLocal
import app.jobs.handlers  # noqa: F401  (registers job handlers)
from app.jobs.executor import recover_interrupted_jobs
from app.jobs.inprocess import InProcessJobRunner

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("financial_guardian")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    with SessionLocal() as session:
        recovered = recover_interrupted_jobs(session)
    if recovered:
        log.warning("Marked %d interrupted job(s) as failed", recovered)
    app.state.job_runner = InProcessJobRunner(SessionLocal, max_workers=settings.job_worker_threads)
    log.info("Financial Guardian API started (env=%s)", settings.app_env)
    yield
    app.state.job_runner.shutdown()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Financial Guardian API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        # Log the full error server-side; never leak internals to the client.
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    app.include_router(api_router)
    return app


app = create_app()
