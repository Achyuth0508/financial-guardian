"""Returns the configured LLM client. Tests replace it with set_llm()."""

from app.config import get_settings
from app.llm.base import LLMClient, LLMUnavailable

_override: LLMClient | None = None


def set_llm(client: LLMClient | None) -> None:
    global _override
    _override = client


def llm_configured() -> bool:
    return _override is not None or bool(get_settings().gemini_api_key)


def get_llm() -> LLMClient:
    if _override is not None:
        return _override
    s = get_settings()
    if not s.gemini_api_key:
        raise LLMUnavailable("GEMINI_API_KEY is not configured")
    from app.llm.gemini import GeminiClient

    return GeminiClient(s.gemini_api_key, s.gemini_model, s.llm_timeout_seconds, s.gemini_fallback_model)
