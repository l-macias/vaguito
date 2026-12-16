from dataclasses import replace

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
from vaguito.modules.ai.infrastructure.providers.gemini.text_request import (
    build_gemini_request,
    build_thinking_config,
    normalize_model_identifier,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import (
    GeminiAPIVersion,
    GeminiTextProfile,
    GeminiThinkingLevel,
    GeminiThinkingMode,
)

PROFILE = GeminiTextProfile(
    provider_slug="example",
    external_id="models/example",
    api_version=GeminiAPIVersion.V1BETA,
    max_generation_tokens=512,
    thinking_mode=GeminiThinkingMode.LEVEL,
    thinking_level=GeminiThinkingLevel.MINIMAL,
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


def example_request() -> TextGenerationRequest:
    return TextGenerationRequest(
        messages=(
            TextMessage(
                role=MessageRole.USER,
                content="Hola",
            ),
            TextMessage(
                role=MessageRole.ASSISTANT,
                content="Hola, soy Vaguito",
            ),
            TextMessage(
                role=MessageRole.USER,
                content="Como estas?",
            ),
        ),
        system_instruction="You are Vaguito.",
        max_output_tokens=128,
    )


@pytest.mark.parametrize(
    ("external_id", "expected"),
    [
        ("example", "example"),
        ("models/example", "example"),
        (
            "models/example-3.5",
            "example-3.5",
        ),
    ],
)
def test_model_identifier_normalization(
    external_id: str,
    expected: str,
) -> None:
    assert normalize_model_identifier(external_id) == expected


@pytest.mark.parametrize(
    "external_id",
    [
        "",
        "models/",
        "../example",
        "models/../example",
        "https://example.com",
        "example?key=test",
        "example#fragment",
        "models/example:generateContent",
        "models/example/another",
        "example%2fother",
    ],
)
def test_unsafe_model_identifiers_are_rejected(
    external_id: str,
) -> None:
    with pytest.raises(ExecutionConfigurationError):
        normalize_model_identifier(
            external_id,
        )


def test_request_uses_fixed_google_endpoint() -> None:
    result = build_gemini_request(
        example_target(),
        example_request(),
        PROFILE,
    )

    assert result.url == (
        "https://generativelanguage.googleapis.com/v1beta/models/example:generateContent"
    )


def test_request_maps_conversation_roles() -> None:
    result = build_gemini_request(
        example_target(),
        example_request(),
        PROFILE,
    )

    assert result.payload["contents"] == [
        {
            "role": "user",
            "parts": [{"text": "Hola"}],
        },
        {
            "role": "model",
            "parts": [{"text": "Hola, soy Vaguito"}],
        },
        {
            "role": "user",
            "parts": [{"text": "Como estas?"}],
        },
    ]


def test_request_preserves_system_instruction() -> None:
    result = build_gemini_request(
        example_target(),
        example_request(),
        PROFILE,
    )

    assert result.payload["systemInstruction"] == {
        "parts": [{"text": "You are Vaguito."}],
    }


def test_request_omits_missing_system_instruction() -> None:
    result = build_gemini_request(
        example_target(),
        replace(
            example_request(),
            system_instruction=None,
        ),
        PROFILE,
    )

    assert "systemInstruction" not in result.payload


def test_request_controls_generation_budget() -> None:
    result = build_gemini_request(
        example_target(),
        example_request(),
        PROFILE,
    )

    assert result.payload["generationConfig"] == {
        "candidateCount": 1,
        "maxOutputTokens": 128,
        "responseMimeType": "text/plain",
        "thinkingConfig": {
            "thinkingLevel": "MINIMAL",
            "includeThoughts": False,
        },
    }


def test_numeric_thinking_budget() -> None:
    profile = replace(
        PROFILE,
        thinking_mode=GeminiThinkingMode.BUDGET,
        thinking_level=None,
        thinking_budget=32,
    )

    assert build_thinking_config(profile) == {
        "thinkingBudget": 32,
        "includeThoughts": False,
    }


def test_thinking_configuration_can_be_omitted() -> None:
    profile = replace(
        PROFILE,
        thinking_mode=GeminiThinkingMode.NONE,
        thinking_level=None,
    )

    assert build_thinking_config(profile) is None


def test_generation_budget_limit() -> None:
    request = replace(
        example_request(),
        max_output_tokens=513,
    )

    with pytest.raises(ExecutionConfigurationError):
        build_gemini_request(
            example_target(),
            request,
            PROFILE,
        )


def test_thinking_budget_must_leave_response_capacity() -> None:
    profile = replace(
        PROFILE,
        thinking_mode=GeminiThinkingMode.BUDGET,
        thinking_level=None,
        thinking_budget=128,
    )

    with pytest.raises(ExecutionConfigurationError):
        build_gemini_request(
            example_target(),
            example_request(),
            profile,
        )


def test_request_does_not_enable_tools() -> None:
    result = build_gemini_request(
        example_target(),
        example_request(),
        PROFILE,
    )

    assert "tools" not in result.payload
    assert "toolConfig" not in result.payload


def test_profile_must_match_target() -> None:
    with pytest.raises(ExecutionConfigurationError):
        build_gemini_request(
            example_target(),
            example_request(),
            replace(
                PROFILE,
                external_id="models/other",
            ),
        )
