from dataclasses import dataclass

from vaguito.modules.ai.domain.economics import (
    validate_positive_integer,
)
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.execution_errors import ExecutionError
from vaguito.modules.ai.domain.inference import TokenEstimate
from vaguito.modules.ai.domain.validation import validate_text


class RequestLimitExceeded(ExecutionError):
    """The request exceeds its configured resource limits."""


class EstimationProfileNotFound(ExecutionError):
    """No explicit estimation profile exists for the target."""


def validate_non_negative_integer(
    value: int,
    field_name: str,
) -> None:
    if not 0 <= value <= 2_147_483_647:
        raise DomainValidationError(f"{field_name} is outside the supported range.")


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestLimits:
    max_messages: int
    max_message_bytes: int
    max_system_instruction_bytes: int
    max_total_content_bytes: int
    max_output_tokens: int

    def __post_init__(self) -> None:
        validate_positive_integer(
            self.max_messages,
            "max_messages",
        )

        validate_positive_integer(
            self.max_message_bytes,
            "max_message_bytes",
        )

        validate_positive_integer(
            self.max_system_instruction_bytes,
            "max_system_instruction_bytes",
        )

        validate_positive_integer(
            self.max_total_content_bytes,
            "max_total_content_bytes",
        )

        validate_positive_integer(
            self.max_output_tokens,
            "max_output_tokens",
        )

        if self.max_message_bytes > self.max_total_content_bytes:
            raise DomainValidationError("Message limit exceeds total content limit.")

        if self.max_system_instruction_bytes > self.max_total_content_bytes:
            raise DomainValidationError("System instruction limit exceeds total content limit.")


@dataclass(frozen=True, slots=True, kw_only=True)
class EstimationProfile:
    provider_slug: str
    adapter: str
    external_id: str | None

    request_overhead_tokens: int
    message_overhead_tokens: int
    system_overhead_tokens: int

    safety_factor_percent: int
    additional_output_tokens: int

    def __post_init__(self) -> None:
        validate_text(
            self.provider_slug,
            "provider_slug",
            64,
        )

        validate_text(
            self.adapter,
            "adapter",
            64,
        )

        if self.external_id is not None:
            validate_text(
                self.external_id,
                "external_id",
                255,
            )

        validate_positive_integer(
            self.request_overhead_tokens,
            "request_overhead_tokens",
        )

        validate_positive_integer(
            self.message_overhead_tokens,
            "message_overhead_tokens",
        )

        validate_positive_integer(
            self.system_overhead_tokens,
            "system_overhead_tokens",
        )

        validate_positive_integer(
            self.safety_factor_percent,
            "safety_factor_percent",
        )

        validate_non_negative_integer(
            self.additional_output_tokens,
            "additional_output_tokens",
        )

        if self.safety_factor_percent < 100:
            raise DomainValidationError("Safety factor cannot be lower than 100 percent.")


@dataclass(frozen=True, slots=True, kw_only=True)
class RequestMetrics:
    message_count: int
    message_bytes: int
    system_instruction_bytes: int
    has_system_instruction: bool

    @property
    def total_content_bytes(self) -> int:
        return self.message_bytes + self.system_instruction_bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenEstimationBreakdown:
    metrics: RequestMetrics

    content_tokens: int
    overhead_tokens: int
    safety_margin_tokens: int

    requested_output_tokens: int
    additional_output_tokens: int

    @property
    def input_tokens(self) -> int:
        return self.content_tokens + self.overhead_tokens + self.safety_margin_tokens

    @property
    def output_tokens(self) -> int:
        return self.requested_output_tokens + self.additional_output_tokens

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def to_estimate(self) -> TokenEstimate:
        return TokenEstimate(
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
        )
