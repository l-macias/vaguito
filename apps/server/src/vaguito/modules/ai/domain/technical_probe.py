from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.capabilities import (
    CapabilityEvidence,
    EvidenceDecision,
)
from vaguito.modules.ai.domain.economics import (
    validate_positive_integer,
)
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.execution_errors import ExecutionError
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    TextExecutionCommand,
    TextExecutionResult,
)
from vaguito.modules.ai.domain.validation import validate_text


class TechnicalEvidenceConflict(ExecutionError):
    """The technical evidence cannot be recorded safely."""


class ProbeStatus(StrEnum):
    VERIFIED = "verified"
    FAILED = "failed"


class ProbeFailureReason(StrEnum):
    UNEXPECTED_TEXT = "unexpected_text"
    INCOMPLETE_RESPONSE = "incomplete_response"
    UNKNOWN_USAGE = "unknown_usage"
    INVALID_EXECUTION = "invalid_execution"
    BUDGET_OVERRUN = "budget_overrun"


@dataclass(frozen=True, slots=True, kw_only=True)
class TextProbeCommand:
    request_id: UUID
    provider_slug: str
    external_id: str
    max_output_tokens: int
    evidence_ttl_seconds: int

    def __post_init__(self) -> None:
        if self.request_id.int == 0:
            raise DomainValidationError("Probe request identifier cannot be empty.")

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

        validate_positive_integer(
            self.max_output_tokens,
            "max_output_tokens",
        )

        validate_positive_integer(
            self.evidence_ttl_seconds,
            "evidence_ttl_seconds",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class TextProbeResult:
    request_id: UUID
    provider_slug: str
    external_id: str
    status: ProbeStatus

    reserved_tokens: int
    actual_tokens: int | None

    failure_reason: ProbeFailureReason | None = None
    evidence: CapabilityEvidence | None = None


class TextProbeExecutor(Protocol):
    async def probe_text(
        self,
        command: TextExecutionCommand,
    ) -> TextExecutionResult: ...


class TechnicalEvidenceRepository(Protocol):
    async def record_verified_text(
        self,
        *,
        target: ExecutionTarget,
        reservation_id: UUID,
        decision: EvidenceDecision,
    ) -> CapabilityEvidence: ...
