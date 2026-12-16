from vaguito.core.config import Settings
from vaguito.infrastructure.database.engine import Database
from vaguito.infrastructure.security.credentials import (
    EnvironmentCredentialResolver,
)
from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
)
from vaguito.modules.ai.application.inference_gateway import (
    InferenceGateway,
)
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.inference import TokenEstimator
from vaguito.modules.ai.infrastructure.composition import (
    build_capability_governance,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_adapter import (
    GeminiTextAdapter,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import (
    GeminiExecutionSettings,
    GeminiTextProfileRegistry,
)
from vaguito.modules.ai.infrastructure.repositories.authorized_execution import (
    SQLAlchemyAuthorizedExecutionRepository,
)
from vaguito.modules.ai.infrastructure.repositories.execution_targets import (
    SQLAlchemyExecutionTargetRepository,
)
from vaguito.modules.ai.infrastructure.token_estimation_settings import (
    TokenEstimationSettings,
    build_token_estimator,
)


def build_inference_gateway(
    database: Database,
    *,
    registry: ExecutionRegistry,
    estimator: TokenEstimator,
    timeout_seconds: float,
) -> InferenceGateway:
    return InferenceGateway(
        targets=SQLAlchemyExecutionTargetRepository(
            database,
        ),
        capabilities=build_capability_governance(
            database,
        ),
        execution_repository=(
            SQLAlchemyAuthorizedExecutionRepository(
                database,
            )
        ),
        registry=registry,
        estimator=estimator,
        timeout_seconds=timeout_seconds,
    )


def build_configured_inference_gateway(
    database: Database,
    *,
    registry: ExecutionRegistry,
    token_settings: TokenEstimationSettings,
    timeout_seconds: float,
) -> InferenceGateway:
    return build_inference_gateway(
        database,
        registry=registry,
        estimator=build_token_estimator(
            token_settings,
        ),
        timeout_seconds=timeout_seconds,
    )


def build_gemini_execution_registry(
    settings: Settings,
    gemini_settings: GeminiExecutionSettings,
    token_settings: TokenEstimationSettings,
) -> ExecutionRegistry:
    registry = ExecutionRegistry(
        require_preflight=True,
    )

    if not gemini_settings.ai_gemini_text_enabled:
        return registry

    profiles = gemini_settings.ai_gemini_text_profiles

    if not profiles:
        raise ExecutionConfigurationError("Gemini execution requires explicit model profiles.")

    if not settings.ai_free_only:
        raise ExecutionConfigurationError("Gemini execution requires free-only configuration.")

    estimation_profiles = {
        (
            profile.provider_slug,
            profile.external_id,
        ): profile
        for profile in token_settings.ai_token_profiles
        if (profile.adapter == "gemini" and profile.external_id is not None)
    }

    for profile in profiles:
        key = (
            profile.provider_slug,
            profile.external_id,
        )

        estimation_profile = estimation_profiles.get(
            key,
        )

        if estimation_profile is None:
            raise ExecutionConfigurationError(
                "Gemini execution requires a model-specific token estimation profile."
            )

        if (
            profile.thinking_budget is not None
            and profile.thinking_budget > estimation_profile.additional_output_tokens
        ):
            raise ExecutionConfigurationError(
                "Thinking budget exceeds its additional token reservation."
            )

    build_token_estimator(
        token_settings,
    )

    adapter = GeminiTextAdapter(
        credentials=EnvironmentCredentialResolver(
            secrets_file=settings.ai_secrets_file,
        ),
        profiles=GeminiTextProfileRegistry(
            profiles,
        ),
        timeout_seconds=(gemini_settings.ai_gemini_text_timeout_seconds),
        max_response_bytes=(gemini_settings.ai_gemini_text_max_response_bytes),
    )

    registry.register_text(
        adapter,
        prepare=adapter.prepare,
    )

    return registry


def build_operational_inference_gateway(
    database: Database,
    *,
    settings: Settings,
    gemini_settings: GeminiExecutionSettings,
    token_settings: TokenEstimationSettings,
    timeout_seconds: float,
) -> InferenceGateway:
    registry = build_gemini_execution_registry(
        settings,
        gemini_settings,
        token_settings,
    )

    return build_configured_inference_gateway(
        database,
        registry=registry,
        token_settings=token_settings,
        timeout_seconds=timeout_seconds,
    )
