from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    ExecutionMode,
)
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    FinishReason,
    MessageRole,
    TextExecutionCommand,
    TextGenerationRequest,
    TextGenerationResponse,
    TextMessage,
    TokenEstimate,
    TokenUsage,
    build_usage_request,
)


def example_request() -> TextGenerationRequest:
    return TextGenerationRequest(
        messages=(
            TextMessage(
                role=MessageRole.USER,
                content="Hello",
            ),
        ),
        max_output_tokens=100,
    )


def test_message_preserves_whitespace() -> None:
    message = TextMessage(
        role=MessageRole.USER,
        content="  Hello world  ",
    )

    assert message.content == "  Hello world  "


@pytest.mark.parametrize(
    "content",
    ["", " ", "\n\t"],
)
def test_empty_message_is_rejected(
    content: str,
) -> None:
    with pytest.raises(DomainValidationError):
        TextMessage(
            role=MessageRole.USER,
            content=content,
        )


def test_request_requires_messages() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_request(),
            messages=(),
        )


def test_request_requires_final_user_message() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_request(),
            messages=(
                TextMessage(
                    role=MessageRole.ASSISTANT,
                    content="Previous answer",
                ),
            ),
        )


def test_output_budget_must_be_positive() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_request(),
            max_output_tokens=0,
        )


def test_blank_system_instruction_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_request(),
            system_instruction=" ",
        )


def test_token_estimate_includes_input_and_output() -> None:
    estimate = TokenEstimate(
        input_tokens=50,
        output_tokens=100,
    )

    assert estimate.total_tokens == 150

    request = build_usage_request(
        estimate,
        ExecutionMode.PROBE,
    )

    assert request.estimated_tokens == 150
    assert request.mode == ExecutionMode.PROBE
    assert request.operation == EconomicOperation.GENERATE_CONTENT


def test_total_estimate_cannot_overflow_storage_range() -> None:
    with pytest.raises(DomainValidationError):
        TokenEstimate(
            input_tokens=2_147_483_647,
            output_tokens=1,
        )


def test_token_usage_can_include_other_token_categories() -> None:
    usage = TokenUsage(
        input_tokens=50,
        output_tokens=100,
        total_tokens=200,
    )

    assert usage.total_tokens == 200


def test_token_usage_rejects_inconsistent_total() -> None:
    with pytest.raises(DomainValidationError):
        TokenUsage(
            input_tokens=100,
            output_tokens=100,
            total_tokens=150,
        )


def test_negative_token_usage_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        TokenUsage(
            total_tokens=-1,
        )


def test_completed_response_requires_text() -> None:
    with pytest.raises(DomainValidationError):
        TextGenerationResponse(
            text="",
            finish_reason=FinishReason.STOP,
            usage=None,
        )


def test_safety_response_may_have_no_text() -> None:
    response = TextGenerationResponse(
        text="",
        finish_reason=FinishReason.SAFETY,
        usage=TokenUsage(total_tokens=20),
    )

    assert response.text == ""


def test_target_rejects_unrelated_model() -> None:
    provider = Provider(
        slug="example",
        display_name="Example",
        adapter="test",
    )

    model = Model(
        provider_id=uuid4(),
        external_id="models/example",
        display_name="Example Model",
    )

    with pytest.raises(DomainValidationError):
        ExecutionTarget(
            provider=provider,
            model=model,
            catalog_revision=1,
        )


def test_execution_command_preserves_request_identifier() -> None:
    request_id = uuid4()

    command = TextExecutionCommand(
        request_id=request_id,
        provider_slug="example",
        external_id="models/example",
        request=example_request(),
    )

    assert command.request_id == request_id


def test_execution_command_rejects_nil_uuid() -> None:
    with pytest.raises(DomainValidationError):
        TextExecutionCommand(
            request_id=UUID(int=0),
            provider_slug="example",
            external_id="models/example",
            request=example_request(),
        )
