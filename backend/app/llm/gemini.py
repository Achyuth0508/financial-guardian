"""Gemini implementation of the LLM interface (google-genai SDK)."""

import json
import time
import uuid
from typing import TypeVar

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from app.llm.base import AgentTurn, CallMeta, LLMError, LLMUnavailable, ToolCallRequest, ToolSpec, sha256
from app.llm.recorder import record_call

T = TypeVar("T", bound=BaseModel)
_RETRYABLE = {429, 500, 502, 503, 504}


class GeminiClient:
    """Calls the primary model; on timeout/overload/server error it switches to the
    fallback model and STAYS on it for the rest of this client's life, so a
    multi-turn conversation never mixes models. Every attempt is recorded in
    llm_calls with the model that actually handled it."""

    def __init__(self, api_key: str, model: str, timeout_s: int = 60, fallback: str | None = None) -> None:
        self.model = model
        self.primary = model
        self.fallback = fallback if fallback and fallback != model else None
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_s * 1000))

    def _call(self, contents, config: types.GenerateContentConfig, meta: CallMeta, prompt_for_hash: str):
        last: Exception | None = None
        max_attempts = 6  # provider overload (429/503) is usually transient; back off patiently
        for attempt in range(max_attempts):
            start = time.monotonic()
            try:
                resp = self._client.models.generate_content(model=self.model, contents=contents, config=config)
                usage = resp.usage_metadata
                record_call(meta=meta, model=self.model, prompt_hash=sha256(prompt_for_hash),
                            latency_ms=int((time.monotonic() - start) * 1000), status="ok",
                            input_tokens=getattr(usage, "prompt_token_count", None),
                            output_tokens=getattr(usage, "candidates_token_count", None))
                return resp
            except errors.APIError as e:
                last = e
                record_call(meta=meta, model=self.model, prompt_hash=sha256(prompt_for_hash),
                            latency_ms=int((time.monotonic() - start) * 1000), status="error", error=str(e)[:500])
                if getattr(e, "code", None) not in _RETRYABLE or attempt == max_attempts - 1:
                    break
                if self.fallback and self.model != self.fallback:
                    self.model = self.fallback  # switch once, then stay
                else:
                    time.sleep(min(30, 4 * 2 ** attempt))
            except Exception as e:  # network errors
                last = e
                record_call(meta=meta, model=self.model, prompt_hash=sha256(prompt_for_hash),
                            latency_ms=int((time.monotonic() - start) * 1000), status="error", error=str(e)[:500])
                break
        raise LLMUnavailable(f"Gemini call failed: {type(last).__name__}: {str(last)[:300]}") from last

    def generate_json(self, *, system: str, prompt: str, schema: type[T], meta: CallMeta) -> T:
        config = types.GenerateContentConfig(
            system_instruction=system, temperature=0.1,
            response_mime_type="application/json", response_json_schema=schema.model_json_schema(),
        )
        resp = self._call(prompt, config, meta, system + prompt)
        try:
            return schema.model_validate_json(resp.text or "")
        except ValidationError as e:
            raise LLMError(f"Model output did not match the required schema: {e.error_count()} errors") from e

    def start_conversation(self, *, system: str, prompt: str, tools: list[ToolSpec], meta: CallMeta) -> "GeminiConversation":
        return GeminiConversation(self, system, prompt, tools, meta)


class GeminiConversation:
    def __init__(self, client: GeminiClient, system: str, prompt: str, tools: list[ToolSpec], meta: CallMeta) -> None:
        self._c = client
        self._meta = meta
        self._system = system
        self._contents: list[types.Content] = [types.Content(role="user", parts=[types.Part(text=prompt)])]
        self._config = types.GenerateContentConfig(
            system_instruction=system, temperature=0.1,
            tools=[types.Tool(function_declarations=[
                types.FunctionDeclaration(name=t.name, description=t.description, parameters_json_schema=t.parameters)
                for t in tools
            ])],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

    def next_turn(self) -> AgentTurn:
        resp = self._c._call(self._contents, self._config, self._meta,
                             self._system + json.dumps([c.model_dump(mode="json") for c in self._contents])[-20000:])
        cand = resp.candidates[0] if resp.candidates else None
        if cand is None or cand.content is None:
            raise LLMError("Model returned no content")
        # Keep the model's content object as-is: Gemini 3 attaches thought
        # signatures to function-call parts that must be sent back unchanged.
        self._contents.append(cand.content)
        calls = [ToolCallRequest(fc.id or str(uuid.uuid4()), fc.name or "", dict(fc.args or {}))
                 for fc in (resp.function_calls or [])]
        text = None if calls else (resp.text or "")
        return AgentTurn(tool_calls=calls, text=text)

    def add_tool_results(self, results: list[tuple[ToolCallRequest, dict]]) -> None:
        self._contents.append(types.Content(role="user", parts=[
            types.Part(function_response=types.FunctionResponse(id=req.call_id, name=req.name, response=res))
            for req, res in results
        ]))

    def add_user_message(self, text: str) -> None:
        self._contents.append(types.Content(role="user", parts=[types.Part(text=text)]))
