import json
import urllib.error

import pytest

from copilot.core.config import Settings
from copilot.providers import factory
from copilot.providers.llm import LLMError, LLMMessage, LLMProvider
from copilot.providers.openai_compatible import MAX_RETRY_WAIT, OpenAICompatibleLLM

KEY = "gsk_test_secret_value"
MESSAGES = [LLMMessage("system", "rules"), LLMMessage("user", "question")]


def reply(text: str = "Use [1].", usage: bool = True) -> bytes:
    body: dict = {"model": "m-1", "choices": [{"message": {"role": "assistant", "content": text}}]}
    if usage:
        body["usage"] = {"prompt_tokens": 120, "completion_tokens": 7}
    return json.dumps(body).encode()


def http_error(code: int, headers: dict | None = None) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://x/chat/completions", code, "err", headers or {}, None)


class FakeTransport:
    """Plays the outcomes in order; the last one repeats. An exception outcome is raised."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append((request, timeout))
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def make(transport, sleeps=None, **options):
    sleeps = [] if sleeps is None else sleeps
    return OpenAICompatibleLLM(
        "https://api.example.com/v1/",
        "m-1",
        KEY,
        transport=transport,
        sleep=sleeps.append,
        **options,
    )


def test_sends_an_openai_style_request():
    transport = FakeTransport(reply())
    make(transport).complete(MESSAGES)
    request, timeout = transport.requests[0]
    assert request.full_url == "https://api.example.com/v1/chat/completions"
    assert request.get_header("Authorization") == f"Bearer {KEY}"
    assert request.get_header("User-agent").startswith("incident-copilot")
    payload = json.loads(request.data)
    assert payload["model"] == "m-1"
    assert payload["temperature"] == 0
    assert payload["messages"] == [
        {"role": "system", "content": "rules"},
        {"role": "user", "content": "question"},
    ]
    assert timeout == 60.0


def test_reads_the_text_the_model_and_the_token_counts():
    response = make(FakeTransport(reply("Use [1]."))).complete(MESSAGES)
    assert response.text == "Use [1]."
    assert response.model == "m-1"
    assert response.prompt_tokens == 120
    assert response.completion_tokens == 7


def test_missing_usage_counts_zero_tokens():
    response = make(FakeTransport(reply(usage=False))).complete(MESSAGES)
    assert (response.prompt_tokens, response.completion_tokens) == (0, 0)


def test_the_text_is_stripped():
    assert make(FakeTransport(reply("  Use [1].\n"))).complete(MESSAGES).text == "Use [1]."


def test_is_an_llm_provider():
    assert isinstance(make(FakeTransport(reply())), LLMProvider)


def test_a_refused_key_is_an_llm_error_that_does_not_show_the_key():
    with pytest.raises(LLMError) as info:
        make(FakeTransport(http_error(401))).complete(MESSAGES)
    assert "401" in str(info.value)
    assert KEY not in str(info.value)


def test_a_network_error_is_an_llm_error():
    transport = FakeTransport(urllib.error.URLError("no route"))
    with pytest.raises(LLMError, match="could not reach"):
        make(transport).complete(MESSAGES)


def test_a_timeout_is_an_llm_error():
    with pytest.raises(LLMError, match="could not reach"):
        make(FakeTransport(TimeoutError("timed out"))).complete(MESSAGES)


@pytest.mark.parametrize(
    "body",
    [b"not json", b"[]", b'{"choices": []}', b'{"choices": [{"message": {"content": null}}]}'],
)
def test_an_unreadable_reply_is_an_llm_error(body):
    with pytest.raises(LLMError):
        make(FakeTransport(body)).complete(MESSAGES)


def test_a_rate_limit_is_retried_after_the_delay_the_service_asks_for():
    transport = FakeTransport(http_error(429, {"Retry-After": "3"}), reply())
    sleeps: list[float] = []
    response = make(transport, sleeps).complete(MESSAGES)
    assert response.text == "Use [1]."
    assert len(transport.requests) == 2
    assert sleeps == [3.0]


def test_it_gives_up_after_the_retries():
    transport = FakeTransport(http_error(429, {"Retry-After": "1"}))
    sleeps: list[float] = []
    with pytest.raises(LLMError, match="rate limit"):
        make(transport, sleeps, max_retries=2).complete(MESSAGES)
    assert len(transport.requests) == 3
    assert len(sleeps) == 2


def test_a_long_requested_wait_fails_at_once():
    transport = FakeTransport(http_error(429, {"Retry-After": "864"}), reply())
    sleeps: list[float] = []
    with pytest.raises(LLMError, match="wait 864 seconds"):
        make(transport, sleeps).complete(MESSAGES)
    assert len(transport.requests) == 1
    assert sleeps == []


def test_the_longest_accepted_wait_is_honoured():
    headers = {"Retry-After": str(MAX_RETRY_WAIT)}
    transport = FakeTransport(http_error(429, headers), reply())
    sleeps: list[float] = []
    make(transport, sleeps).complete(MESSAGES)
    assert sleeps == [MAX_RETRY_WAIT]


def test_a_client_error_is_not_retried():
    transport = FakeTransport(http_error(401))
    sleeps: list[float] = []
    with pytest.raises(LLMError):
        make(transport, sleeps).complete(MESSAGES)
    assert len(transport.requests) == 1
    assert sleeps == []


def test_no_messages_is_refused():
    with pytest.raises(ValueError):
        make(FakeTransport(reply())).complete([])


@pytest.mark.parametrize(
    ("base_url", "model", "key"),
    [("", "m", "k"), ("https://x", "", "k"), ("https://x", "m", "")],
)
def test_it_needs_an_address_a_model_and_a_key(base_url, model, key):
    with pytest.raises(ValueError):
        OpenAICompatibleLLM(base_url, model, key)


def test_only_http_addresses_are_accepted():
    with pytest.raises(ValueError, match="https"):
        OpenAICompatibleLLM("file:///etc/passwd", "m", "k")


@pytest.fixture
def fresh_cache():
    factory.get_llm.cache_clear()
    yield
    factory.get_llm.cache_clear()


def use(monkeypatch, **values):
    settings = Settings(_env_file=None, **values)
    monkeypatch.setattr(factory, "get_settings", lambda: settings)


def test_the_factory_builds_the_provider(monkeypatch, fresh_cache):
    use(monkeypatch, llm_provider="openai_compatible", llm_model="m-1", llm_api_key=KEY)
    assert isinstance(factory.get_llm(), OpenAICompatibleLLM)


@pytest.mark.parametrize("values", [{}, {"llm_api_key": ""}])
def test_without_a_key_only_the_model_call_fails(monkeypatch, fresh_cache, values):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    use(monkeypatch, llm_provider="openai_compatible", **values)
    llm = factory.get_llm()
    assert isinstance(llm, LLMProvider)
    with pytest.raises(LLMError, match="LLM_API_KEY"):
        llm.complete(MESSAGES)


def test_a_real_model_is_the_default(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "openai_compatible"
    assert settings.llm_model == "openai/gpt-oss-20b"


def test_the_factory_refuses_a_missing_model(monkeypatch, fresh_cache):
    use(monkeypatch, llm_provider="openai_compatible", llm_model="", llm_api_key=KEY)
    with pytest.raises(ValueError, match="LLM_MODEL"):
        factory.get_llm()


def test_the_key_is_hidden_when_the_settings_are_printed():
    settings = Settings(_env_file=None, llm_api_key=KEY)
    assert KEY not in repr(settings)
    assert KEY not in str(settings)


def test_a_timeout_is_retried_then_succeeds():
    transport = FakeTransport(TimeoutError("timed out"), reply())
    sleeps: list[float] = []
    response = make(transport, sleeps).complete(MESSAGES)
    assert response.text == "Use [1]."
    assert len(transport.requests) == 2
    assert sleeps == [2.0]


def test_a_network_error_gives_up_after_the_retries():
    transport = FakeTransport(urllib.error.URLError("no route"))
    sleeps: list[float] = []
    with pytest.raises(LLMError, match="could not reach"):
        make(transport, sleeps, max_retries=2).complete(MESSAGES)
    assert len(transport.requests) == 3
    assert sleeps == [2.0, 4.0]


def test_an_empty_reply_says_why_it_is_empty():
    reply_body = {"choices": [{"message": {"content": ""}, "finish_reason": "length"}]}
    body = json.dumps(reply_body).encode()
    with pytest.raises(LLMError, match="finish reason: length"):
        make(FakeTransport(body)).complete(MESSAGES)


def test_the_token_limit_comes_from_the_settings(monkeypatch):
    settings = Settings(
        _env_file=None,
        llm_provider="openai_compatible",
        llm_model="m-1",
        llm_api_key=KEY,
        llm_max_tokens=1234,
    )
    monkeypatch.setattr(factory, "get_settings", lambda: settings)
    factory.get_llm.cache_clear()
    try:
        assert factory.get_llm().max_tokens == 1234
    finally:
        factory.get_llm.cache_clear()


def test_a_reply_cut_short_is_refused(monkeypatch, fresh_cache):
    body = {"choices": [{"message": {"content": "Purge, and do not"}, "finish_reason": "length"}]}
    llm = OpenAICompatibleLLM("https://example.test/v1", "m", KEY)
    with pytest.raises(LLMError, match="cut the reply short"):
        llm._parse(json.dumps(body).encode())
