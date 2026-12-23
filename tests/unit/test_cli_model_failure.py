import argparse
from collections.abc import Sequence

import pytest

from copilot import cli
from copilot.providers.llm import LLMError, LLMMessage, LLMResponse


class BrokenLLM:
    name = "broken"

    def complete(self, messages: Sequence[LLMMessage]) -> LLMResponse:
        raise LLMError("the model service rate limit was reached (HTTP 429); try again later")


class FailingAnswerService:
    def __init__(self, search, llm, threshold):
        self.llm = llm

    def answer(self, *args, **kwargs):
        self.llm.complete([])


def test_a_model_failure_ends_the_command_with_a_clear_message(monkeypatch):
    monkeypatch.setattr(cli, "SearchService", lambda *args: None)
    monkeypatch.setattr(cli, "get_reranker", lambda: None)
    monkeypatch.setattr(cli, "get_llm", lambda: BrokenLLM())
    monkeypatch.setattr(cli, "AnswerService", FailingAnswerService)
    args = argparse.Namespace(
        query="q",
        limit=5,
        service=None,
        doc_type=None,
        threshold=-1.0,
        mock_reply=None,
        show_prompt=False,
    )
    with pytest.raises(SystemExit) as info:
        cli.answer_question(None, None, args)
    assert "rate limit" in str(info.value.code)
