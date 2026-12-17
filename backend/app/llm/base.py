"""Provider-neutral LLM interface.

Two capabilities are needed:
  generate_json   - one-shot structured output validated against a Pydantic model
  conversation    - multi-turn tool calling for the investigation agent

The LLM never receives database handles or credentials. It only sees text we
put in the prompt and can only *request* tools; our code decides whether and
how to execute them.
"""

import hashlib
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


class LLMUnavailable(LLMError):
    """No API key configured, or the provider cannot be reached."""


@dataclass
class CallMeta:
    purpose: str
    user_id: int | None = None
    investigation_id: int | None = None
    agent_run_id: int | None = None


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict  # JSON schema (from the tool's Pydantic args model)


@dataclass
class ToolCallRequest:
    call_id: str
    name: str
    args: dict


@dataclass
class AgentTurn:
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    text: str | None = None


class Conversation(Protocol):
    def next_turn(self) -> AgentTurn: ...
    def add_tool_results(self, results: list[tuple[ToolCallRequest, dict]]) -> None: ...
    def add_user_message(self, text: str) -> None: ...


class LLMClient(Protocol):
    model: str

    def generate_json(self, *, system: str, prompt: str, schema: type[T], meta: CallMeta) -> T: ...

    def start_conversation(self, *, system: str, prompt: str, tools: list[ToolSpec], meta: CallMeta) -> Conversation: ...


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compact(value: Any, limit: int = 6000) -> str:
    """Serialize a tool result for the model, truncated to keep prompts bounded."""
    import json

    s = json.dumps(value, default=str, separators=(",", ":"))
    return s if len(s) <= limit else s[:limit] + '..."[truncated]"'
