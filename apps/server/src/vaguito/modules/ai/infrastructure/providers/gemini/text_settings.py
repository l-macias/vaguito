import math
from dataclasses import dataclass
from enum import StrEnum

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)

from vaguito.modules.ai.domain.economics import (
    validate_positive_integer,
)
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.inference import ExecutionTarget
from vaguito.modules.ai.domain.validation import validate_text


class GeminiThinkingMode(StrEnum):
    NONE = "none"
    BUDGET = "budget"
    LEVEL = "level"


class GeminiThinkingLevel(StrEnum):
    MINIMAL = "MINIMAL"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class GeminiAPIVersion(StrEnum):
    V1 = "v1"
    V1BETA = "v1beta"


@dataclass(frozen=True, slots=True, kw_only=True)
class GeminiTextProfile:
    provider_slug: str
    external_id: str
    api_version: GeminiAPIVersion

    max_generation_tokens: int
    thinking_mode: GeminiThinkingMode

    thinking_budget: int | None = None
    thinking_level: GeminiThinkingLevel | None = None

    def __post_init__(self) -> None:
        validate_text(
            self.provider_slug,
            "provider_slug",
            64,
        )

        validate_text(
            self.external_id,
            "external_id",
            255,
        )

        validate_positive_integer(
            self.max_generation_tokens,
            "max_generation_tokens",
        )

        match self.thinking_mode:
            case GeminiThinkingMode.NONE:
                if self.thinking_budget is not None or self.thinking_level is not None:
                    raise DomainValidationError("Thinking configuration is inconsistent.")

            case GeminiThinkingMode.BUDGET:
                if (
                    self.thinking_budget is None
                    or self.thinking_budget < 0
                    or self.thinking_level is not None
                ):
                    raise DomainValidationError("A non-negative thinking budget is required.")

                if self.thinking_budget >= self.max_generation_tokens:
                    raise DomainValidationError("Thinking budget must leave generation capacity.")

            case GeminiThinkingMode.LEVEL:
                if self.thinking_level is None or self.thinking_budget is not None:
                    raise DomainValidationError("A thinking level is required.")

            case _:
                raise DomainValidationError("Unsupported thinking mode.")


class GeminiTextProfileRegistry:
    def __init__(
        self,
        profiles: tuple[GeminiTextProfile, ...],
    ) -> None:
        self._profiles: dict[
            tuple[str, str],
            GeminiTextProfile,
        ] = {}

        for profile in profiles:
            key = (
                profile.provider_slug,
                profile.external_id,
            )

            if key in self._profiles:
                raise ExecutionConfigurationError("Duplicate Gemini execution profile.")

            self._profiles[key] = profile

    def resolve(
        self,
        target: ExecutionTarget,
    ) -> GeminiTextProfile:
        if target.provider.adapter != "gemini":
            raise ExecutionConfigurationError("Execution target is not a Gemini provider.")

        profile = self._profiles.get(
            (
                target.provider.slug,
                target.model.external_id,
            )
        )

        if profile is None:
            raise ExecutionConfigurationError("No Gemini text execution profile is configured.")

        return profile


class GeminiExecutionSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="VAGUITO_",
        extra="ignore",
        case_sensitive=False,
    )

    ai_gemini_text_enabled: bool = False

    ai_gemini_text_timeout_seconds: float = Field(
        default=30.0,
        gt=0,
        allow_inf_nan=False,
    )

    ai_gemini_text_max_response_bytes: int = Field(
        default=1_048_576,
        gt=0,
        le=16_777_216,
    )

    ai_gemini_text_profiles: tuple[
        GeminiTextProfile,
        ...,
    ] = ()


def validate_transport_timeout(
    timeout_seconds: float,
) -> None:
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ExecutionConfigurationError("Gemini transport timeout must be finite and positive.")
