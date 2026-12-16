import json
from dataclasses import replace

import pytest
from vaguito.core.config import get_settings
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.inference import ExecutionTarget
from vaguito.modules.ai.domain.token_estimation import EstimationProfile
from vaguito.modules.ai.infrastructure.execution_composition import (
    build_gemini_execution_registry,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import (
    GeminiAPIVersion,
    GeminiExecutionSettings,
    GeminiTextProfile,
    GeminiTextProfileRegistry,
    GeminiThinkingLevel,
    GeminiThinkingMode,
)
from vaguito.modules.ai.infrastructure.token_estimation_settings import (
    TokenEstimationSettings,
)

PROFILE = GeminiTextProfile(
    provider_slug="example",
    external_id="models/example",
    api_version=GeminiAPIVersion.V1BETA,
    max_generation_tokens=512,
    thinking_mode=GeminiThinkingMode.LEVEL,
    thinking_level=GeminiThinkingLevel.MINIMAL,
)

ESTIMATION_PROFILE = EstimationProfile(
    provider_slug="example",
    adapter="gemini",
    external_id="models/example",
    request_overhead_tokens=32,
    message_overhead_tokens=16,
    system_overhead_tokens=8,
    safety_factor_percent=125,
    additional_output_tokens=128,
)


def example_target() -> ExecutionTarget:
    provider = Provider(
        slug="example",
        display_name="Example Provider",
        adapter="gemini",
    )

    model = Model(
        provider_id=provider.id,
        external_id="models/example",
        display_name="Example Model",
    )

    return ExecutionTarget(
        provider=provider,
        model=model,
        catalog_revision=1,
    )


def test_gemini_execution_is_disabled_by_default() -> None:
    settings = GeminiExecutionSettings()

    assert settings.ai_gemini_text_enabled is False

    registry = build_gemini_execution_registry(
        get_settings(),
        settings,
        TokenEstimationSettings(),
    )

    assert registry.list_text_adapters() == ()


def test_missing_execution_profiles_are_rejected() -> None:
    settings = GeminiExecutionSettings(
        ai_gemini_text_enabled=True,
    )

    with pytest.raises(ExecutionConfigurationError):
        build_gemini_execution_registry(
            get_settings(),
            settings,
            TokenEstimationSettings(),
        )


def test_missing_estimation_profile_is_rejected() -> None:
    settings = GeminiExecutionSettings(
        ai_gemini_text_enabled=True,
        ai_gemini_text_profiles=(PROFILE,),
    )

    with pytest.raises(ExecutionConfigurationError):
        build_gemini_execution_registry(
            get_settings(),
            settings,
            TokenEstimationSettings(),
        )


def test_specific_profiles_allow_registry_construction() -> None:
    settings = GeminiExecutionSettings(
        ai_gemini_text_enabled=True,
        ai_gemini_text_profiles=(PROFILE,),
    )

    registry = build_gemini_execution_registry(
        get_settings(),
        settings,
        TokenEstimationSettings(
            ai_token_profiles=(ESTIMATION_PROFILE,),
        ),
    )

    assert registry.contains_text("gemini")


def test_duplicate_execution_profiles_are_rejected() -> None:
    with pytest.raises(ExecutionConfigurationError):
        GeminiTextProfileRegistry(
            (PROFILE, PROFILE),
        )


def test_thinking_level_requires_value() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            PROFILE,
            thinking_level=None,
        )


def test_thinking_level_cannot_include_budget() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            PROFILE,
            thinking_budget=32,
        )


def test_none_mode_cannot_include_thinking_level() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            PROFILE,
            thinking_mode=GeminiThinkingMode.NONE,
        )


def test_negative_thinking_budget_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            PROFILE,
            thinking_mode=GeminiThinkingMode.BUDGET,
            thinking_level=None,
            thinking_budget=-1,
        )


def test_zero_thinking_budget_can_be_configured() -> None:
    profile = replace(
        PROFILE,
        thinking_mode=GeminiThinkingMode.BUDGET,
        thinking_level=None,
        thinking_budget=0,
    )

    assert profile.thinking_budget == 0


def test_budget_requires_generation_capacity() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            PROFILE,
            thinking_mode=GeminiThinkingMode.BUDGET,
            thinking_level=None,
            thinking_budget=512,
        )


def test_exact_model_profile_is_resolved() -> None:
    registry = GeminiTextProfileRegistry(
        (PROFILE,),
    )

    assert registry.resolve(example_target()) == PROFILE


def test_unrelated_model_profile_is_rejected() -> None:
    registry = GeminiTextProfileRegistry(
        (
            replace(
                PROFILE,
                external_id="models/other",
            ),
        ),
    )

    with pytest.raises(ExecutionConfigurationError):
        registry.resolve(
            example_target(),
        )


def test_other_provider_profile_is_rejected() -> None:
    registry = GeminiTextProfileRegistry(
        (
            replace(
                PROFILE,
                provider_slug="other",
            ),
        ),
    )

    with pytest.raises(ExecutionConfigurationError):
        registry.resolve(
            example_target(),
        )


def test_settings_load_execution_profiles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "VAGUITO_AI_GEMINI_TEXT_PROFILES",
        json.dumps(
            [
                {
                    "provider_slug": "example",
                    "external_id": "models/example",
                    "api_version": "v1beta",
                    "max_generation_tokens": 512,
                    "thinking_mode": "level",
                    "thinking_level": "MINIMAL",
                }
            ]
        ),
    )

    settings = GeminiExecutionSettings()

    assert settings.ai_gemini_text_profiles == (PROFILE,)
