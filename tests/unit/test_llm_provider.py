import pytest

from copilot.providers.llm import LLMMessage, LLMProvider, MockLLM

MESSAGES = [
    LLMMessage("system", "Answer from sources."),
    LLMMessage("user", "What now?"),
]


def test_replies_come_in_order() -> None:
    llm = MockLLM(["first", "second"])
    assert llm.complete(MESSAGES).text == "first"
    assert llm.complete(MESSAGES).text == "second"


def test_last_reply_repeats_when_exhausted() -> None:
    llm = MockLLM(["only"])
    assert [llm.complete(MESSAGES).text for _ in range(3)] == ["only"] * 3


def test_calls_are_recorded() -> None:
    llm = MockLLM()
    llm.complete(MESSAGES)
    assert llm.calls == [MESSAGES]


def test_token_counts_are_word_counts() -> None:
    llm = MockLLM(["one two three"])
    response = llm.complete(MESSAGES)
    assert response.prompt_tokens == 5
    assert response.completion_tokens == 3
    assert response.model == "mock"


def test_empty_replies_are_rejected() -> None:
    with pytest.raises(ValueError):
        MockLLM([])


def test_no_messages_are_rejected() -> None:
    with pytest.raises(ValueError):
        MockLLM().complete([])


def test_mock_is_an_llm_provider() -> None:
    assert isinstance(MockLLM(), LLMProvider)
