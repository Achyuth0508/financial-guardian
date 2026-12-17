"""Deterministic scripted LLM for tests. It records what it was asked."""

from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel

from app.llm.base import AgentTurn, CallMeta, ToolCallRequest, ToolSpec

T = TypeVar("T", bound=BaseModel)


class FakeLLM:
    model = "fake-llm"

    def __init__(self, json_responder: Callable[[str, str, type], dict] | None = None,
                 turns: list[AgentTurn] | Callable[[list], AgentTurn] | None = None) -> None:
        self.json_responder = json_responder
        self.turns = turns or []
        self.prompts: list[str] = []
        self.tool_results: list[tuple[ToolCallRequest, dict]] = []
        self.tools_offered: list[str] = []

    def generate_json(self, *, system: str, prompt: str, schema: type[T], meta: CallMeta) -> T:
        self.prompts.append(prompt)
        assert self.json_responder is not None, "FakeLLM has no json_responder"
        return schema.model_validate(self.json_responder(system, prompt, schema))

    def start_conversation(self, *, system: str, prompt: str, tools: list[ToolSpec], meta: CallMeta):
        self.prompts.append(prompt)
        self.tools_offered = [t.name for t in tools]
        return _FakeConversation(self)


class _FakeConversation:
    def __init__(self, llm: FakeLLM) -> None:
        self.llm = llm
        self.i = 0
        self.history: list = []

    def next_turn(self) -> AgentTurn:
        if callable(self.llm.turns):
            return self.llm.turns(self.history)
        if self.i >= len(self.llm.turns):
            return AgentTurn(text="done")
        t = self.llm.turns[self.i]
        self.i += 1
        return t

    def add_tool_results(self, results):
        self.llm.tool_results.extend(results)
        self.history.extend(results)

    def add_user_message(self, text: str) -> None:
        self.history.append(("user", text))
