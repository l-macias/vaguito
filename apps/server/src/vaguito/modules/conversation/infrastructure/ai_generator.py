from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.economics import EconomicOperation, ExecutionMode, ReservationStatus
from vaguito.modules.ai.domain.enums import RoutePurpose
from vaguito.modules.ai.domain.fallback_execution import (
    FallbackExecutionResult,
    FallbackStoppedError,
)
from vaguito.modules.ai.domain.inference import (
    FinishReason,
    MessageRole,
    TextGenerationRequest,
    TextMessage,
)
from vaguito.modules.ai.domain.routed_execution import (
    NoEligibleModelError,
    RoutedTextExecutionCommand,
)
from vaguito.modules.ai.domain.routing import RoutingRequest
from vaguito.modules.conversation.domain.context_window import ContextWindow
from vaguito.modules.conversation.domain.exceptions import ConversationError
from vaguito.modules.conversation.domain.turns import GeneratedReply, GenerationRejectedError
from vaguito.modules.conversation.domain.validation import validate_integer


class RoutedGenerator(Protocol):
    async def generate_text(
        self, command: RoutedTextExecutionCommand
    ) -> FallbackExecutionResult: ...


class AIConversationGenerator:
    """Adapt conversation context to the existing governed text execution path."""

    def __init__(self, gateway: RoutedGenerator, *, max_output_tokens: int) -> None:
        validate_integer(max_output_tokens, "output tokens", minimum=1)
        self._gateway = gateway
        self._max_output_tokens = max_output_tokens

    async def generate(self, *, turn_id: UUID, context: ContextWindow) -> GeneratedReply:
        request = TextGenerationRequest(
            messages=tuple(
                TextMessage(
                    role=MessageRole(message.role.value),
                    content=(
                        context.user_prefix + message.content
                        if message.id == context.messages[-1].id
                        else message.content
                    ),
                )
                for message in context.messages
            ),
            system_instruction=context.conversation.system_instruction,
            max_output_tokens=self._max_output_tokens,
        )
        command = RoutedTextExecutionCommand(
            request_id=turn_id,
            routing_request=RoutingRequest(purpose=RoutePurpose.CONVERSATION, request=request),
        )
        try:
            result = await self._gateway.generate_text(command)
        except NoEligibleModelError:
            raise GenerationRejectedError("No eligible conversation model.") from None
        except FallbackStoppedError as error:
            if error.attempts and all(
                attempt.failure is not None and attempt.failure.retryable
                for attempt in error.attempts
            ):
                raise GenerationRejectedError(
                    "All eligible alternatives rejected execution."
                ) from None
            raise
        execution = result.execution
        reservation = execution.reservation
        usage = execution.response.usage
        if (
            execution.request_id != turn_id
            or reservation.id != turn_id
            or reservation.model_id != execution.model_id
            or reservation.status != ReservationStatus.FINALIZED
            or reservation.mode != ExecutionMode.INFERENCE
            or reservation.operation != EconomicOperation.GENERATE_CONTENT
            or usage is None
            or reservation.actual_tokens != usage.total_tokens
            or execution.response.finish_reason != FinishReason.STOP
        ):
            raise ConversationError("No reconciled, complete conversation response.")
        return GeneratedReply(content=execution.response.text, actual_tokens=usage.total_tokens)
