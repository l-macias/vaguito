from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.exceptions import (
    AIDomainError,
    DomainValidationError,
)
from vaguito.modules.ai.domain.validation import (
    validate_aware_datetime,
    validate_text,
)


class EconomicError(AIDomainError):
    """Base error for economic governance."""


class EconomicPolicyDenied(EconomicError):
    """The operation has no valid economic authorization."""


class QuotaExceeded(EconomicError):
    """The local quota is insufficient."""


class ReservationConflict(EconomicError):
    """The reservation cannot perform the requested transition."""


class EconomicClassification(StrEnum):
    FREE_CONFIRMED = "free_confirmed"
    UNKNOWN = "unknown"
    PAID = "paid"
    REVOKED = "revoked"


class EconomicOperation(StrEnum):
    GENERATE_CONTENT = "generate_content"
    EMBED_CONTENT = "embed_content"


class ExecutionMode(StrEnum):
    INFERENCE = "inference"
    PROBE = "probe"


class ReservationStatus(StrEnum):
    RESERVED = "reserved"
    DISPATCHED = "dispatched"
    FINALIZED = "finalized"
    CANCELLED = "cancelled"


def validate_positive_integer(
    value: int,
    field_name: str,
) -> None:
    if not 1 <= value <= 2_147_483_647:
        raise DomainValidationError(f"{field_name} must be a positive 32-bit integer.")


@dataclass(frozen=True, slots=True, kw_only=True)
class QuotaLimits:
    rpm: int
    tpm: int
    rpd: int

    def __post_init__(self) -> None:
        validate_positive_integer(self.rpm, "rpm")
        validate_positive_integer(self.tpm, "tpm")
        validate_positive_integer(self.rpd, "rpd")


@dataclass(frozen=True, slots=True, kw_only=True)
class QuotaGroup:
    id: UUID
    provider_id: UUID
    slug: str
    limits: QuotaLimits
    blocked: bool
    revision: int


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyDecision:
    classification: EconomicClassification
    reference: str
    expires_at: datetime
    allow_inference: bool = False
    allow_probe: bool = False

    def __post_init__(self) -> None:
        validate_text(self.reference, "reference", 500)

        validate_aware_datetime(
            self.expires_at,
            "expires_at",
        )

        if self.classification != EconomicClassification.FREE_CONFIRMED and (
            self.allow_inference or self.allow_probe
        ):
            raise DomainValidationError("Non-free policies cannot authorize execution.")


@dataclass(frozen=True, slots=True, kw_only=True)
class EconomicPolicy:
    id: UUID
    model_id: UUID
    group_id: UUID
    operation: EconomicOperation
    revision: int
    decision: PolicyDecision


@dataclass(frozen=True, slots=True, kw_only=True)
class UsageRequest:
    operation: EconomicOperation
    mode: ExecutionMode
    estimated_tokens: int

    def __post_init__(self) -> None:
        validate_positive_integer(
            self.estimated_tokens,
            "estimated_tokens",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class UsageReservation:
    id: UUID
    model_id: UUID
    group_id: UUID
    policy_id: UUID
    policy_revision: int
    group_revision: int
    mode: ExecutionMode
    operation: EconomicOperation
    status: ReservationStatus
    reserved_tokens: int
    accounted_tokens: int
    actual_tokens: int | None
    created_at: datetime
    accounted_at: datetime
    dispatched_at: datetime | None
    finalized_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class QuotaConsumption:
    minute_requests: int
    minute_tokens: int
    daily_requests: int


def ensure_policy_allows(
    decision: PolicyDecision,
    mode: ExecutionMode,
    now: datetime,
) -> None:
    validate_aware_datetime(now, "now")

    if decision.classification != EconomicClassification.FREE_CONFIRMED:
        raise EconomicPolicyDenied("Free usage is not confirmed.")

    if decision.expires_at <= now:
        raise EconomicPolicyDenied("Economic policy has expired.")

    allowed = decision.allow_inference if mode == ExecutionMode.INFERENCE else decision.allow_probe

    if not allowed:
        raise EconomicPolicyDenied("Execution mode is not economically authorized.")


def ensure_quota_available(
    limits: QuotaLimits,
    consumption: QuotaConsumption,
    requested_tokens: int,
) -> None:
    validate_positive_integer(
        requested_tokens,
        "requested_tokens",
    )

    if consumption.minute_requests + 1 > limits.rpm:
        raise QuotaExceeded("Local RPM limit exceeded.")

    if consumption.minute_tokens + requested_tokens > limits.tpm:
        raise QuotaExceeded("Local TPM limit exceeded.")

    if consumption.daily_requests + 1 > limits.rpd:
        raise QuotaExceeded("Local RPD limit exceeded.")


class EconomicRepository(Protocol):
    async def configure_group(
        self,
        provider_slug: str,
        group_slug: str,
        limits: QuotaLimits,
        acknowledge_block: bool,
    ) -> QuotaGroup: ...

    async def configure_policy(
        self,
        provider_slug: str,
        external_id: str,
        group_slug: str,
        operation: EconomicOperation,
        decision: PolicyDecision,
    ) -> EconomicPolicy: ...

    async def list_groups(
        self,
        provider_slug: str,
    ) -> list[QuotaGroup]: ...

    async def list_policies(
        self,
        provider_slug: str,
        external_id: str,
    ) -> list[EconomicPolicy]: ...

    async def reserve(
        self,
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
