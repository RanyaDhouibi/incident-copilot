from copilot.providers.factory import get_llm
from copilot.providers.llm import LLMProvider, MockLLM


def test_default_llm_is_the_mock() -> None:
    assert isinstance(get_llm(), MockLLM)


def test_llm_is_created_once_and_is_a_provider() -> None:
    assert get_llm() is get_llm()
    assert isinstance(get_llm(), LLMProvider)
