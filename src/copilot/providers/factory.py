from functools import lru_cache

from copilot.core.config import get_settings
from copilot.providers.embeddings import (
    EmbeddingProvider,
    FakeEmbeddingProvider,
    FastEmbedProvider,
)
from copilot.providers.extractive import ExtractiveLLM
from copilot.providers.llm import LLMProvider, MockLLM
from copilot.providers.openai_compatible import OpenAICompatibleLLM
from copilot.providers.rerankers import FakeReranker, FastEmbedReranker, Reranker


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    """The embedding provider chosen in the settings, created once per process."""
    settings = get_settings()
    if settings.embedding_provider == "fake":
        return FakeEmbeddingProvider()
    return FastEmbedProvider(settings.embedding_model, settings.embedding_cache_dir)


@lru_cache
def get_reranker() -> Reranker:
    """The reranker chosen in the settings. Its model is loaded on first use, not here."""
    settings = get_settings()
    if settings.reranker_provider == "fake":
        return FakeReranker()
    return FastEmbedReranker(settings.reranker_model, settings.embedding_cache_dir)


@lru_cache
def get_llm() -> LLMProvider:
    """The answer writer chosen in the settings."""
    settings = get_settings()
    if settings.llm_provider == "mock":
        return MockLLM()
    if settings.llm_provider == "extractive":
        return ExtractiveLLM()
    if settings.llm_provider == "openai_compatible":
        if settings.llm_api_key is None:
            raise ValueError("LLM_API_KEY is required when LLM_PROVIDER=openai_compatible")
        if not settings.llm_model:
            raise ValueError("LLM_MODEL is required when LLM_PROVIDER=openai_compatible")
        return OpenAICompatibleLLM(
            settings.llm_base_url,
            settings.llm_model,
            settings.llm_api_key.get_secret_value(),
            timeout=settings.llm_timeout_seconds,
            max_tokens=settings.llm_max_tokens,
        )
    raise ValueError(f"unknown llm provider: {settings.llm_provider}")
