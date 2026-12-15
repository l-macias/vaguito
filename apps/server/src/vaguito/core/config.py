from functools import lru_cache
from importlib.metadata import version
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="VAGUITO_",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Vaguito"

    environment: Literal[
        "development",
        "testing",
        "production",
    ] = "development"

    debug: bool = False

    host: str = "127.0.0.1"

    port: int = Field(
        default=8000,
        ge=1,
        le=65535,
    )

    log_level: Literal[
        "DEBUG",
        "INFO",
        "WARNING",
        "ERROR",
        "CRITICAL",
    ] = "INFO"

    database_url: str = "sqlite+aiosqlite:///./data/vaguito.db"

    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = None
    gemini_live_model: str | None = None

    ai_free_only: bool = True

    ai_discovery_timeout_seconds: float = Field(
        default=30.0,
        gt=0,
        allow_inf_nan=False,
    )

    ai_secrets_file: Path = Path(".env.secrets")

    @property
    def app_version(self) -> str:
        return version("vaguito-server")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
