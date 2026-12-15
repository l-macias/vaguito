from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.economics import (
    ReservationStatus,
    UsageReservation,
    validate_positive_integer,
)
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.validation import validate_text


class RecoveryDisposition(StrEnum):
    CANCELLED = "cancelled"
    FINALIZED_UNKNOWN = "finalized_unknown"
    ALREADY_TERMINAL = "already_terminal"


@dataclass(frozen=True, slots=True, kw_only=True)
class ReservationRecord:
    provider_slug: str
    external_id: str
    group_slug: str
    reservation: UsageReservation


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveryCommand:
    provider_slug: str
    reservation_id: UUID
    minimum_age_seconds: int
    reference: str
    confirm_offline: bool

    def __post_init__(self) -> None:
        validate_text(
            self.provider_slug,
            "provider_slug",
            64,
        )

        validate_text(
            self.reference,
            "reference",
            500,
        )

        validate_positive_integer(
            self.minimum_age_seconds,
            "minimum_age_seconds",
        )

        if not self.confirm_offline:
            raise DomainValidationError(
                "Recovery requires confirmation that execution processes are stopped."
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveryResult:
    disposition: RecoveryDisposition
    record: ReservationRecord

    @property
    def changed(self) -> bool:
        return self.disposition != RecoveryDisposition.ALREADY_TERMINAL


class ReservationRecoveryRepository(Protocol):
    async def list_records(
        self,
        provider_slug: str,
        status: ReservationStatus | None,
        limit: int,
    ) -> list[ReservationRecord]: ...

    async def get_record(
        self,
        provider_slug: str,
        reservation_id: UUID,
    ) -> ReservationRecord: ...

    async def recover(
        self,
        command: RecoveryCommand,
    ) -> RecoveryResult: ...
