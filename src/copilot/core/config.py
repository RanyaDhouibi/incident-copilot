from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "incident-copilot"
    environment: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"
    # Valeur par défaut = identifiants de dev local uniquement.
    database_url: str = "postgresql+psycopg://copilot:copilot@localhost:5432/copilot"
    # "fastembed" runs a local model. "fake" needs nothing (tests, quick demos).
    embedding_provider: Literal["fastembed", "fake"] = "fastembed"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_cache_dir: str = "~/.cache/fastembed"
    # The reranker reads a question and a passage together. Cached like the embeddings.
    reranker_provider: Literal["fastembed", "fake"] = "fastembed"
    reranker_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    # Who writes answers. "mock" is scripted. "extractive" copies sentences from the sources.
    # Neither is a language model. "openai_compatible" calls a real model over HTTP (Groq,
    # Mistral, ...): it needs LLM_MODEL and LLM_API_KEY. The key lives in .env only.
    llm_provider: Literal["mock", "extractive", "openai_compatible"] = "mock"
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_model: str = ""
    llm_api_key: SecretStr | None = None
    llm_timeout_seconds: float = 60.0
    # A reasoning model spends part of this on its thinking before it writes the answer.
    llm_max_tokens: int = 2000
    # Prices in US dollars per million tokens. They stay 0 for the scripted mock.
    llm_input_price_per_million: float = 0.0
    llm_output_price_per_million: float = 0.0
    # Load the models when the API starts, instead of on the first request.
    preload_models: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
