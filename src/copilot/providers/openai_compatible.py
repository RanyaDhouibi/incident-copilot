"""A real language model reached over an OpenAI-compatible HTTP API (Groq, Mistral, ...).

Only the standard library is used, so the Docker image needs nothing new. The key goes in one
header. It is never written to a log or to an error message.
"""

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence

from copilot.providers.llm import LLMError, LLMMessage, LLMResponse

# (request, timeout in seconds) -> body of the reply. The tests replace it by a fake.
Transport = Callable[[urllib.request.Request, float], bytes]

# Worth trying again: the service is busy, not unhappy with the request.
RETRY_STATUSES = frozenset({429, 503})
MAX_RETRY_WAIT = 60.0
# Some services refuse the default Python user agent.
USER_AGENT = "incident-copilot/0.1"


def send(request: urllib.request.Request, timeout: float) -> bytes:
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def retry_wait(error: urllib.error.HTTPError, attempt: int) -> float:
    """Seconds to wait before trying again: what the service asks for, else 2, 4, 8..."""
    fallback = 2.0 ** (attempt + 1)
    value = error.headers.get("Retry-After") if error.headers else None
    try:
        seconds = float(value) if value is not None else fallback
    except ValueError:
        seconds = fallback
    return min(max(seconds, 0.0), MAX_RETRY_WAIT)


def requested_wait(error: urllib.error.HTTPError) -> float | None:
    """The Retry-After sent by the service, in seconds, if it sent a number."""
    value = error.headers.get("Retry-After") if error.headers else None
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def describe_http_error(status: int) -> str:
    if status in (401, 403):
        return f"the model service refused the request (HTTP {status}); check LLM_API_KEY"
    if status == 429:
        return "the model service rate limit was reached (HTTP 429); try again later"
    return f"the model service answered HTTP {status}"


class OpenAICompatibleLLM:
    """Calls POST {base_url}/chat/completions with the messages, at temperature 0."""

    name = "openai_compatible"

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str,
        *,
        timeout: float = 60.0,
        temperature: float = 0.0,
        max_tokens: int = 800,
        max_retries: int = 3,
        transport: Transport = send,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not base_url.startswith(("https://", "http://")):
            raise ValueError("base_url must start with https:// or http://")
        if not model:
            raise ValueError("a model name is required")
        if not api_key:
            raise ValueError("an API key is required")
        if max_retries < 0:
            raise ValueError("max_retries must not be negative")
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self._api_key = api_key
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.max_retries = max_retries
        self.transport = transport
        self.sleep = sleep

    def complete(self, messages: Sequence[LLMMessage]) -> LLMResponse:
        if not messages:
            raise ValueError("at least one message is required")
        return self._parse(self._send(self._request(messages)))

    def _request(self, messages: Sequence[LLMMessage]) -> urllib.request.Request:
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        return urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                "User-Agent": USER_AGENT,
            },
            method="POST",
        )

    def _send(self, request: urllib.request.Request) -> bytes:
        for attempt in range(self.max_retries + 1):
            try:
                return self.transport(request, self.timeout)
            except urllib.error.HTTPError as error:
                asked = requested_wait(error)
                too_long = asked is not None and asked > MAX_RETRY_WAIT
                if error.code in RETRY_STATUSES and not too_long and attempt < self.max_retries:
                    self.sleep(retry_wait(error, attempt))
                    continue
                message = describe_http_error(error.code)
                if too_long:
                    message += f" (it asks to wait {asked:.0f} seconds)"
                raise LLMError(message) from None
            except OSError as error:
                if attempt < self.max_retries:
                    self.sleep(min(2.0 ** (attempt + 1), MAX_RETRY_WAIT))
                    continue
                raise LLMError(f"could not reach the model service ({error})") from None
        raise LLMError("the model service did not answer")

    def _parse(self, body: bytes) -> LLMResponse:
        try:
            data = json.loads(body)
            choice = data["choices"][0]
            text = choice["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise LLMError("the model service sent a reply that cannot be read") from None
        if not isinstance(text, str) or not text.strip():
            finish = choice.get("finish_reason")
            raise LLMError(f"the model service sent an empty reply (finish reason: {finish})")
        # Half a procedure is dangerous: its last line may be what not to do.
        if choice.get("finish_reason") == "length":
            raise LLMError(
                "the model service cut the reply short (finish reason: length): "
                "raise LLM_MAX_TOKENS"
            )
        usage = data.get("usage") or {}
        return LLMResponse(
            text.strip(),
            str(data.get("model") or self.model),
            int(usage.get("prompt_tokens") or 0),
            int(usage.get("completion_tokens") or 0),
        )
