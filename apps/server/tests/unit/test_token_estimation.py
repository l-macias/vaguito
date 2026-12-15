from dataclasses import replace

import pytest
from vaguito.modules.ai.application.request_validation import (
    RequestValidator,
    bounded_utf8_size,
)
from vaguito.modules.ai.application.token_estimator import (
    ConservativeTokenEstimator,
    EstimationProfileRegistry,
)
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.exceptions import DomainValidationError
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
    EstimationProfile,
    EstimationProfileNotFound,
    RequestLimitExceeded,
    RequestLimits,
)

LIMITS = RequestLimits(
    max_messages=4,
    max_message_bytes=16,
    max_system_instruction_bytes=16,
    max_total_content_bytes=32,
    max_output_tokens=128,
)

PROFILE = EstimationProfile(
    provider_slug="example",
    adapter="test",
    external_id="models/example",
    request_overhead_tokens=32,
    message_overhead_tokens=16,
    system_overhead_tokens=8,
    safety_factor_percent=125,
    additional_output_tokens=64,
)


def example_target() -> ExecutionTarget:
    provider = Provider(
        slug="example",
        display_name="Example Provider",
        adapter="test",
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


def example_request(
    content: str = "Hola",
) -> TextGenerationRequest:
    return TextGenerationRequest(
        messages=(
            TextMessage(
                role=MessageRole.USER,
                content=content,
            ),
        ),
        max_output_tokens=32,
    )


def build_estimator(
    profiles: tuple[EstimationProfile, ...] = (PROFILE,),
) -> ConservativeTokenEstimator:
    return ConservativeTokenEstimator(
        validator=RequestValidator(
            LIMITS,
        ),
        profiles=EstimationProfileRegistry(
            profiles,
        ),
    )


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("Hola", 4),
        ("á", 2),
        ("你", 3),
        ("😀", 4),
        ("a😀", 5),
    ],
)
def test_utf8_content_size(
    content: str,
    expected: int,
) -> None:
    assert (
        bounded_utf8_size(
            content,
            16,
            "Content",
        )
        == expected
    )


def test_invalid_unicode_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        bounded_utf8_size(
            "\ud800",
            16,
            "Content",
        )


def test_exact_byte_limit_is_allowed() -> None:
    assert (
        bounded_utf8_size(
            "😀" * 4,
            16,
            "Content",
        )
        == 16
    )


def test_multibyte_content_cannot_bypass_limit() -> None:
    with pytest.raises(RequestLimitExceeded):
        bounded_utf8_size(
            "😀" * 5,
            16,
            "Content",
        )


def test_oversized_ascii_content_is_rejected() -> None:
    with pytest.raises(RequestLimitExceeded):
        bounded_utf8_size(
            "x" * 17,
            16,
            "Content",
        )


def test_inconsistent_request_limits_are_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            LIMITS,
            max_message_bytes=33,
        )


def test_inconsistent_system_limit_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            LIMITS,
            max_system_instruction_bytes=33,
        )


def test_message_count_limit() -> None:
    request = example_request()

    request = replace(
        request,
        messages=request.messages * 5,
    )

    with pytest.raises(RequestLimitExceeded):
        RequestValidator(LIMITS).validate(
            request,
        )


def test_exact_message_count_limit_is_allowed() -> None:
    request = example_request()

    request = replace(
        request,
        messages=request.messages * 4,
    )

    metrics = RequestValidator(
        LIMITS,
    ).validate(request)

    assert metrics.message_count == 4
    assert metrics.message_bytes == 16


def test_output_limit() -> None:
    request = replace(
        example_request(),
        max_output_tokens=129,
    )

    with pytest.raises(RequestLimitExceeded):
        RequestValidator(LIMITS).validate(
            request,
        )


def test_exact_output_limit_is_allowed() -> None:
    request = replace(
        example_request(),
        max_output_tokens=128,
    )

    metrics = RequestValidator(
        LIMITS,
    ).validate(request)

    assert metrics.message_count == 1


def test_system_instruction_limit() -> None:
    request = replace(
        example_request(),
        system_instruction="x" * 17,
    )

    with pytest.raises(RequestLimitExceeded):
        RequestValidator(LIMITS).validate(
            request,
        )


def test_total_content_limit() -> None:
    request = example_request(
        "x" * 16,
    )

    request = replace(
        request,
        messages=request.messages * 3,
    )

    with pytest.raises(RequestLimitExceeded):
        RequestValidator(LIMITS).validate(
            request,
        )


def test_system_instruction_counts_towards_total() -> None:
    request = example_request(
        "x" * 12,
    )

    request = replace(
        request,
        messages=request.messages * 2,
        system_instruction="x" * 9,
    )

    with pytest.raises(RequestLimitExceeded):
        RequestValidator(LIMITS).validate(
            request,
        )


def test_exact_total_content_limit_is_allowed() -> None:
    request = example_request(
        "x" * 16,
    )

    request = replace(
        request,
        system_instruction="x" * 16,
    )

    metrics = RequestValidator(
        LIMITS,
    ).validate(request)

    assert metrics.total_content_bytes == 32
    assert metrics.has_system_instruction is True


def test_message_validation_counts_all_roles() -> None:
    request = example_request()

    request = replace(
        request,
        messages=(
            TextMessage(
                role=MessageRole.USER,
                content="Hola",
            ),
            TextMessage(
                role=MessageRole.ASSISTANT,
                content="Bien",
            ),
            *request.messages,
        ),
    )

    metrics = RequestValidator(
        LIMITS,
    ).validate(request)

    assert metrics.message_count == 3
    assert metrics.message_bytes == 12


def test_profile_rejects_small_safety_factor() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            PROFILE,
            safety_factor_percent=99,
        )


def test_profile_rejects_negative_extra_output() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            PROFILE,
            additional_output_tokens=-1,
        )


def test_profile_rejects_missing_request_overhead() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            PROFILE,
            request_overhead_tokens=0,
        )


def test_duplicate_profiles_are_rejected() -> None:
    with pytest.raises(ExecutionConfigurationError):
        EstimationProfileRegistry(
            (PROFILE, PROFILE),
        )


def test_exact_profile_has_priority() -> None:
    general = replace(
        PROFILE,
        external_id=None,
        safety_factor_percent=150,
    )

    registry = EstimationProfileRegistry(
        (general, PROFILE),
    )

    assert registry.resolve(example_target()) == PROFILE


def test_explicit_provider_profile_is_supported() -> None:
    general = replace(
        PROFILE,
        external_id=None,
    )

    registry = EstimationProfileRegistry(
        (general,),
    )

    assert registry.resolve(example_target()) == general


def test_missing_profile_is_rejected() -> None:
    with pytest.raises(EstimationProfileNotFound):
        EstimationProfileRegistry(()).resolve(
            example_target(),
        )


def test_profile_cannot_cross_provider_scope() -> None:
    profile = replace(
        PROFILE,
        provider_slug="another-provider",
        external_id=None,
    )

    with pytest.raises(EstimationProfileNotFound):
        EstimationProfileRegistry(
            (profile,),
        ).resolve(example_target())


def test_profile_cannot_cross_adapter_scope() -> None:
    profile = replace(
        PROFILE,
        adapter="another-adapter",
        external_id=None,
    )

    with pytest.raises(EstimationProfileNotFound):
        EstimationProfileRegistry(
            (profile,),
        ).resolve(example_target())


def test_specific_profile_cannot_match_unrelated_model() -> None:
    profile = replace(
        PROFILE,
        external_id="models/another-model",
    )

    with pytest.raises(EstimationProfileNotFound):
        EstimationProfileRegistry(
            (profile,),
        ).resolve(example_target())


def test_estimation_breakdown() -> None:
    result = build_estimator().breakdown(
        example_target(),
        example_request(),
    )

    # 4 content bytes + 32 request overhead
    # + 16 message overhead = 52 base tokens.
    # 52 * 125% = 65 estimated input tokens.

    assert result.content_tokens == 4
    assert result.overhead_tokens == 48
    assert result.safety_margin_tokens == 13
    assert result.input_tokens == 65
    assert result.requested_output_tokens == 32
    assert result.additional_output_tokens == 64
    assert result.output_tokens == 96
    assert result.total_tokens == 161


def test_estimate_matches_breakdown() -> None:
    estimator = build_estimator()

    target = example_target()
    request = example_request()

    result = estimator.breakdown(
        target,
        request,
    )

    estimate = estimator.estimate(
        target,
        request,
    )

    assert estimate == result.to_estimate()


def test_system_instruction_has_additional_overhead() -> None:
    request = replace(
        example_request(),
        system_instruction="Test",
    )

    result = build_estimator().breakdown(
        example_target(),
        request,
    )

    assert result.content_tokens == 8
    assert result.overhead_tokens == 56
    assert result.input_tokens == 80


def test_safety_margin_rounds_upwards() -> None:
    result = build_estimator().breakdown(
        example_target(),
        example_request("a"),
    )

    # 49 * 125% = 61.25, rounded upwards.
    assert result.input_tokens == 62


def test_reasoning_budget_is_reserved() -> None:
    profile = replace(
        PROFILE,
        additional_output_tokens=512,
    )

    estimate = build_estimator(
        (profile,),
    ).estimate(
        example_target(),
        example_request(),
    )

    assert estimate.output_tokens == 544


def test_no_additional_output_can_be_configured() -> None:
    profile = replace(
        PROFILE,
        additional_output_tokens=0,
    )

    estimate = build_estimator(
        (profile,),
    ).estimate(
        example_target(),
        example_request(),
    )

    assert estimate.output_tokens == 32


def test_estimation_rejects_storage_overflow() -> None:
    profile = replace(
        PROFILE,
        additional_output_tokens=2_147_483_647,
    )

    with pytest.raises(DomainValidationError):
        build_estimator(
            (profile,),
        ).estimate(
            example_target(),
            example_request(),
        )
