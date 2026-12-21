from functools import lru_cache

from copilot.core.config import get_settings
from copilot.providers.embeddings import (
    EmbeddingProvider,
    FakeEmbeddingProvider,
    FastEmbedProvider,
)


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    """The embedding provider chosen in the settings, created once per process."""
    settings = get_settings()
    if settings.embedding_provider == "fake":
        return FakeEmbeddingProvider()
    return FastEmbedProvider(settings.embedding_model, settings.embedding_cache_dir)
