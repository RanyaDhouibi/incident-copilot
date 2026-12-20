from collections.abc import Iterator

import pytest
from pydantic import ValidationError

from copilot.core.config import Settings, get_settings
from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.providers.factory import get_embedding_provider


@pytest.fixture
def fake_provider_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("EMBEDDING_PROVIDER", "fake")
    get_settings.cache_clear()
    get_embedding_provider.cache_clear()
    yield
    get_settings.cache_clear()
    get_embedding_provider.cache_clear()


def test_the_factory_builds_the_fake_provider_when_asked(fake_provider_settings: None) -> None:
    provider = get_embedding_provider()
    assert isinstance(provider, FakeEmbeddingProvider)
    assert provider is get_embedding_provider()


def test_an_unknown_provider_name_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EMBEDDING_PROVIDER", "magic")
    with pytest.raises(ValidationError):
        Settings()
