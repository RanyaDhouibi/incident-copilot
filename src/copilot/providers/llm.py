"""Language-model interface and a deterministic mock used by the tests."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

Role = Literal["system", "user"]


@dataclass(frozen=True)
class LLMMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class LLMResponse:
    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int


class LLMError(RuntimeError):
    """The language model could not answer: network, rate limit, refused key, unreadable reply."""


@runtime_checkable
class LLMProvider(Protocol):
    """The only boundary between the application and a language model."""

    name: str

    def complete(self, messages: Sequence[LLMMessage]) -> LLMResponse: ...


class MissingKeyLLM:
    """Stands in for the real model when no key is set: search and abstention still work."""

    name = "openai_compatible"

    def complete(self, messages: Sequence[LLMMessage]) -> LLMResponse:
        raise LLMError("no API key: set LLM_API_KEY in .env (see the README)")


def count_words(text: str) -> int:
    """Rough token estimate used by the mock (one word counts as one token)."""
    return len(text.split())


class MockLLM:
    """Returns scripted replies in order; the last reply repeats when exhausted."""

    name = "mock"

    def __init__(self, replies: Sequence[str] = ("Mock answer.",)) -> None:
        if not replies:
            raise ValueError("MockLLM needs at least one reply")
        self._replies = list(replies)
        self.calls: list[list[LLMMessage]] = []

    def complete(self, messages: Sequence[LLMMessage]) -> LLMResponse:
        if not messages:
            raise ValueError("at least one message is required")
        self.calls.append(list(messages))
        index = min(len(self.calls) - 1, len(self._replies) - 1)
        text = self._replies[index]
        prompt_tokens = sum(count_words(message.content) for message in messages)
        return LLMResponse(text, self.name, prompt_tokens, count_words(text))
