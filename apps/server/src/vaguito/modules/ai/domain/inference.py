from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, cast
from uuid import UUID

from vaguito.modules.ai.domain.capabilities import CapabilityReport
from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    ExecutionMode,
    UsageRequest,
    UsageReservation,
    validate_positive_integer,
)
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.validation import validate_text


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class FinishReason(StrEnum):
    STOP = "stop"
    MAX_TOKENS = "max_tokens"
    SAFETY = "safety"
    OTHER = "other"


def validate_message_role(value: object) -> None:
    if not isinstance(value, MessageRole):
        raise DomainValidationError("Invalid message role.")


def validate_finish_reason(value: object) -> None:
    if not isinstance(value, FinishReason):
        raise DomainValidationError("Invalid finish reason.")


@dataclass(frozen=True, slots=True, kw_only=True)
class TextMessage:
    role: MessageRole
    content: str

    def __post_init__(self) -> None:
        validate_message_role(self.role)

        if not self.content.strip():
            raise DomainValidationError("Message content cannot be empty.")


def validate_messages(value: object) -> None:
    if not isinstance(value, tuple):
        raise DomainValidationError("Messages must be an immutable tuple.")

    messages = cast(tuple[object, ...], value)

    if not messages:
        raise DomainValidationError("At least one message is required.")

    if not all(isinstance(message, TextMessage) for message in messages):
        raise DomainValidationError("Invalid message collection.")


@dataclass(frozen=True, slots=True, kw_only=True)
class TextGenerationRequest:
    messages: tuple[TextMessage, ...]
    max_output_tokens: int
    system_instruction: str | None = None

    def __post_init__(self) -> None:
        validate_messages(self.messages)

        if self.messages[-1].role != MessageRole.USER:
            raise DomainValidationError("The last message must belong to the user.")

        if self.system_instruction is not None and not self.system_instruction.strip():
            raise DomainValidationError("System instruction cannot be empty.")

        validate_positive_integer(
            self.max_output_tokens,
            "max_output_tokens",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenEstimate:
    input_tokens: int
    output_tokens: int

    def __post_init__(self) -> None:
        validate_positive_integer(
            self.input_tokens,
            "input_tokens",
        )

        validate_positive_integer(
            self.output_tokens,
            "output_tokens",
        )

        validate_positive_integer(
            self.total_tokens,
            "total_tokens",
        )

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenUsage:
    total_tokens: int
    input_tokens: int | None = None
    output_tokens: int | None = None

    def __post_init__(self) -> None:
        values = (
            self.total_tokens,
            self.input_tokens,
            self.output_tokens,
        )

        for value in values:
            if value is not None and not 0 <= value <= 2_147_483_647:
                raise DomainValidationError("Token usage is outside the supported range.")

        known_tokens = (self.input_tokens or 0) + (self.output_tokens or 0)

        if known_tokens > self.total_tokens:
            raise DomainValidationError("Total usage is lower than its known components.")


@dataclass(frozen=True, slots=True, kw_only=True)
class TextGenerationResponse:
    text: str
    finish_reason: FinishReason
    usage: TokenUsage | None

    def __post_init__(self) -> None:
        validate_finish_reason(self.finish_reason)

        if self.finish_reason == FinishReason.STOP and not self.text.strip():
            raise DomainValidationError("A completed text response cannot be empty.")


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutionTarget:
    provider: Provider
    model: Model
    catalog_revision: int

    def __post_init__(self) -> None:
        if self.model.provider_id != self.provider.id:
            raise DomainValidationError("Model does not belong to the execution provider.")

        if self.catalog_revision < 0:
            raise DomainValidationError("Invalid catalog revision.")


@dataclass(frozen=True, slots=True, kw_only=True)
class TextExecutionCommand:
    provider_slug: str
    external_id: str
    request: TextGenerationRequest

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


@dataclass(frozen=True, slots=True, kw_only=True)
class TextExecutionResult:
    reservation_id: UUID
    model_id: UUID
    provider_slug: str
    external_id: str
    response: TextGenerationResponse
    reservation: UsageReservation


class ExecutionTargetRepository(Protocol):
    async def resolve(
        self,
        provider_slug: str,
        external_id: str,
    ) -> ExecutionTarget: ...


class TextExecutionAdapter(Protocol):
    @property
    def adapter(self) -> str: ...

    async def generate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TextGenerationResponse: ...


class TokenEstimator(Protocol):
    def estimate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TokenEstimate: ...


class CapabilityReader(Protocol):
    async def report(
        self,
        provider_slug: str,
        external_id: str,
    ) -> CapabilityReport: ...


class EconomicExecutionPort(Protocol):
    async def reserve(
        self,
        *,
        provider_slug: str,
        external_id: str,
        request: UsageRequest,
    ) -> UsageReservation: ...

    async def dispatch(
        self,
        reservation_id: UUID,
    ) -> UsageReservation: ...

    async def finalize(
        self,
        reservation_id: UUID,
        actual_tokens: int | None,
    ) -> UsageReservation: ...

    async def cancel(
        self,
        reservation_id: UUID,
    ) -> UsageReservation: ...


def build_usage_request(
    estimate: TokenEstimate,
    mode: ExecutionMode,
) -> UsageRequest:
    return UsageRequest(
        operation=EconomicOperation.GENERATE_CONTENT,
        mode=mode,
        estimated_tokens=estimate.total_tokens,
    )
