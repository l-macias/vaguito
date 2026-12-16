from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)

from vaguito.modules.ai.application.request_validation import (
    RequestValidator,
)
from vaguito.modules.ai.application.token_estimator import (
    ConservativeTokenEstimator,
    EstimationProfileRegistry,
)
from vaguito.modules.ai.domain.token_estimation import (
    EstimationProfile,
    RequestLimits,
)


def default_request_limits() -> RequestLimits:
    return RequestLimits(
        max_messages=64,
        max_message_bytes=8192,
        max_system_instruction_bytes=8192,
        max_total_content_bytes=32768,
        max_output_tokens=2048,
    )


class TokenEstimationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="VAGUITO_",
        extra="ignore",
        case_sensitive=False,
    )

    ai_token_request_limits: RequestLimits = Field(
        default_factory=default_request_limits,
    )

    ai_token_profiles: tuple[
        EstimationProfile,
        ...,
    ] = ()


def build_token_estimator(
    settings: TokenEstimationSettings,
) -> ConservativeTokenEstimator:
    return ConservativeTokenEstimator(
        validator=RequestValidator(
            settings.ai_token_request_limits,
        ),
        profiles=EstimationProfileRegistry(
            settings.ai_token_profiles,
        ),
    )
