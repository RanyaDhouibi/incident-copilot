from functools import lru_cache
from typing import Literal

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
