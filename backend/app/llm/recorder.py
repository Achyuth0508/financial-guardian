"""Persists one llm_calls row per model call, in its own short transaction, so
the record survives even when the caller's transaction rolls back."""

import logging

from app.db import SessionLocal
from app.llm.base import CallMeta
from app.models.documents import LlmCall

log = logging.getLogger(__name__)


def record_call(*, meta: CallMeta, model: str, prompt_hash: str, latency_ms: int, status: str,
                input_tokens: int | None = None, output_tokens: int | None = None, error: str | None = None) -> None:
    try:
        with SessionLocal() as s:
            s.add(LlmCall(
                purpose=meta.purpose, model=model, user_id=meta.user_id, investigation_id=meta.investigation_id,
                agent_run_id=meta.agent_run_id, prompt_sha256=prompt_hash, input_tokens=input_tokens,
                output_tokens=output_tokens, latency_ms=latency_ms, status=status, error=(error or "")[:2000] or None,
            ))
            s.commit()
    except Exception:  # logging must never break the request
        log.exception("Could not record LLM call")
