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


@lru_cache
def get_settings() -> Settings:
    return Settings()
