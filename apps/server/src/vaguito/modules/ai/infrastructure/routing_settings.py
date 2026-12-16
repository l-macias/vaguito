from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class RoutingSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="VAGUITO_",
        extra="ignore",
        case_sensitive=False,
    )

    # Conservative bound: the economic query repeats the candidate IDs three times.
    # Keep comfortably below SQLite's historical 999-parameter limit.
    ai_routing_max_candidates: int = Field(default=100, ge=1, le=256)
