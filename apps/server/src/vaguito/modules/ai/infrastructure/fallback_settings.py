from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class FallbackSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="VAGUITO_",
        extra="ignore",
        case_sensitive=False,
    )

    # Includes the initial attempt. One disables alternative attempts.
    ai_fallback_max_attempts: int = Field(default=3, ge=1, le=256)
