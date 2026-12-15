import json

import pytest
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    MessageRole,
    TextGenerationRequest,
    TextMessage,
)
from vaguito.modules.ai.domain.token_estimation import (
    EstimationProfileNotFound,
    RequestLimitExceeded,
)
from vaguito.modules.ai.infrastructure.token_estimation_settings import (
    TokenEstimationSettings,
    build_token_estimator,
)


def example_target() -> ExecutionTarget:
    provider = Provider(
        slug="settings-provider",
        display_name="Settings Provider",
        adapter="test",
    )

    model = Model(
        provider_id=provider.id,
        external_id="models/settings-example",
        display_name="Settings Model",
    )

    return ExecutionTarget(
        provider=provider,
        model=model,
        catalog_revision=1,
    )


def example_request() -> TextGenerationRequest:
    return TextGenerationRequest(
        messages=(
            TextMessage(
                role=MessageRole.USER,
                content="Hello",
            ),
        ),
        max_output_tokens=32,
    )


def profile_data() -> dict[str, object]:
    return {
        "provider_slug": "settings-provider",
        "adapter": "test",
        "external_id": "models/settings-example",
        "request_overhead_tokens": 32,
        "message_overhead_tokens": 16,
        "system_overhead_tokens": 8,
        "safety_factor_percent": 125,
        "additional_output_tokens": 64,
    }


def test_default_settings_are_fail_closed() -> None:
    settings = TokenEstimationSettings()

    assert settings.ai_token_profiles == ()
    assert settings.ai_token_request_limits.max_messages == 64

    estimator = build_token_estimator(
        settings,
    )

    with pytest.raises(EstimationProfileNotFound):
        estimator.estimate(
            example_target(),
            example_request(),
        )


def test_profiles_are_loaded_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "VAGUITO_AI_TOKEN_PROFILES",
        json.dumps(
            [profile_data()],
        ),
    )

    settings = TokenEstimationSettings()

    assert len(settings.ai_token_profiles) == 1

    estimator = build_token_estimator(
        settings,
    )

    estimate = estimator.estimate(
        example_target(),
        example_request(),
    )

    # 5 + 32 + 16 = 53.
    # 53 * 125% = 66.25, rounded up.
    assert estimate.input_tokens == 67
    assert estimate.output_tokens == 96
    assert estimate.total_tokens == 163


def test_request_limits_are_loaded_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "VAGUITO_AI_TOKEN_REQUEST_LIMITS",
        json.dumps(
            {
                "max_messages": 2,
                "max_message_bytes": 4,
                "max_system_instruction_bytes": 8,
                "max_total_content_bytes": 16,
                "max_output_tokens": 64,
            }
        ),
    )

    monkeypatch.setenv(
        "VAGUITO_AI_TOKEN_PROFILES",
        json.dumps(
            [profile_data()],
        ),
    )

    settings = TokenEstimationSettings()

    assert settings.ai_token_request_limits.max_message_bytes == 4

    estimator = build_token_estimator(
        settings,
    )

    with pytest.raises(RequestLimitExceeded):
        estimator.estimate(
            example_target(),
            example_request(),
        )


def test_duplicate_environment_profiles_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = profile_data()

    monkeypatch.setenv(
        "VAGUITO_AI_TOKEN_PROFILES",
        json.dumps(
            [profile, profile],
        ),
    )

    settings = TokenEstimationSettings()

    with pytest.raises(ExecutionConfigurationError):
        build_token_estimator(settings)
