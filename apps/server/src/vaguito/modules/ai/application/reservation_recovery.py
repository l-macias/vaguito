from uuid import UUID

from vaguito.modules.ai.domain.economics import ReservationStatus
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.recovery import (
    RecoveryCommand,
    RecoveryResult,
    ReservationRecord,
    ReservationRecoveryRepository,
)
from vaguito.modules.ai.domain.validation import validate_text


class ReservationRecoveryService:
    def __init__(
        self,
        repository: ReservationRecoveryRepository,
    ) -> None:
        self._repository = repository

    async def list_records(
        self,
        *,
        provider_slug: str,
        status: ReservationStatus | None = None,
        limit: int = 50,
    ) -> list[ReservationRecord]:
        validate_text(
            provider_slug,
            "provider_slug",
            64,
        )

        if not 1 <= limit <= 1000:
            raise DomainValidationError("Ledger limit must be between 1 and 1000.")

        return await self._repository.list_records(
            provider_slug,
            status,
            limit,
        )

    async def get_record(
        self,
        *,
        provider_slug: str,
        reservation_id: UUID,
    ) -> ReservationRecord:
        validate_text(
            provider_slug,
            "provider_slug",
            64,
        )

        return await self._repository.get_record(
            provider_slug,
            reservation_id,
        )

    async def recover(
        self,
        command: RecoveryCommand,
    ) -> RecoveryResult:
        return await self._repository.recover(
            command,
        )
