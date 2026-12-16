from datetime import timedelta
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.infrastructure.database.ownership import ExecutionBusyError
from vaguito.modules.ai.domain.administration import AuditAction
from vaguito.modules.ai.domain.economics import (
    ReservationConflict,
    ReservationStatus,
)
from vaguito.modules.ai.domain.exceptions import (
    CatalogNotFoundError,
    DomainValidationError,
)
from vaguito.modules.ai.domain.recovery import (
    RecoveryCommand,
    RecoveryDisposition,
    RecoveryResult,
    ReservationRecord,
)
from vaguito.modules.ai.infrastructure.mappers import normalize_datetime
from vaguito.modules.ai.infrastructure.models import (
    AIModel,
    AIProvider,
)
from vaguito.modules.ai.infrastructure.models.economics import (
    AIQuotaGroup,
    AIUsageReservation,
)
from vaguito.modules.ai.infrastructure.repositories.economics import (
    MINUTE_WINDOW,
    SQLAlchemyEconomicRepository,
    reservation_to_domain,
)

type RecoveryRow = tuple[
    AIUsageReservation,
    AIProvider,
    AIModel,
    AIQuotaGroup,
]


def record_to_domain(
    row: RecoveryRow,
) -> ReservationRecord:
    reservation, provider, model, group = row

    return ReservationRecord(
        provider_slug=provider.slug,
        external_id=model.external_id,
        group_slug=group.slug,
        reservation=reservation_to_domain(
            reservation,
        ),
    )


class SQLAlchemyReservationRecoveryRepository(
    SQLAlchemyEconomicRepository,
):
    def _scoped_query(
        self,
        provider_slug: str,
    ) -> Select[
        AIUsageReservation,
        AIProvider,
        AIModel,
        AIQuotaGroup,
    ]:
        return (
            select(
                AIUsageReservation,
                AIProvider,
                AIModel,
                AIQuotaGroup,
            )
            .select_from(AIUsageReservation)
            .join(
                AIModel,
                AIModel.id == AIUsageReservation.model_id,
            )
            .join(
                AIProvider,
                AIProvider.id == AIModel.provider_id,
            )
            .join(
                AIQuotaGroup,
                AIQuotaGroup.id == AIUsageReservation.group_id,
            )
            .where(
                AIProvider.slug == provider_slug,
                AIQuotaGroup.provider_id == AIProvider.id,
            )
        )

    async def _load_scoped(
        self,
        session: AsyncSession,
        provider_slug: str,
        reservation_id: UUID,
    ) -> RecoveryRow:
        statement = self._scoped_query(
            provider_slug,
        ).where(
            AIUsageReservation.id == reservation_id,
        )

        result = await session.execute(statement)

        row = result.tuples().one_or_none()

        if row is None:
            raise CatalogNotFoundError("Reservation was not found for the selected provider.")

        return row

    async def list_records(
        self,
        provider_slug: str,
        status: ReservationStatus | None,
        limit: int,
    ) -> list[ReservationRecord]:
        async with self._database.session() as session:
            await self._provider(
                session,
                provider_slug,
            )

            statement = self._scoped_query(
                provider_slug,
            )

            if status is not None:
                statement = statement.where(
                    AIUsageReservation.status == status.value,
                )

            statement = statement.order_by(
                AIUsageReservation.created_at,
                AIUsageReservation.id,
            ).limit(limit)

            result = await session.execute(
                statement,
            )

            return [record_to_domain(row) for row in result.tuples()]

    async def get_record(
        self,
        provider_slug: str,
        reservation_id: UUID,
    ) -> ReservationRecord:
        async with self._database.session() as session:
            row = await self._load_scoped(
                session,
                provider_slug,
                reservation_id,
            )

            return record_to_domain(row)

    async def recover(
        self,
        command: RecoveryCommand,
    ) -> RecoveryResult:
        minimum_age = timedelta(
            seconds=command.minimum_age_seconds,
        )

        if minimum_age < MINUTE_WINDOW:
            raise DomainValidationError(
                "Recovery age cannot be shorter than the economic reservation window."
            )

        async with self._transaction() as transaction:
            session, revision, now = transaction

            row = await self._load_scoped(
                session,
                command.provider_slug,
                command.reservation_id,
            )

            reservation, provider, model, group = row

            previous_status = ReservationStatus(
                reservation.status,
            )

            if previous_status in (
                ReservationStatus.FINALIZED,
                ReservationStatus.CANCELLED,
            ):
                return RecoveryResult(
                    disposition=(RecoveryDisposition.ALREADY_TERMINAL),
                    record=record_to_domain(row),
                )

            # A SQLite writer already excludes new claims until commit.
            try:
                with self._database.execution_guard(command.reservation_id):
                    pass
            except ExecutionBusyError:
                raise ReservationConflict("Execution ownership unavailable.") from None

            if reservation.actual_tokens is not None or reservation.finalized_at is not None:
                raise ReservationConflict(
                    "Pending reservation has inconsistent reconciliation data."
                )

            if previous_status == ReservationStatus.RESERVED:
                if reservation.dispatched_at is not None:
                    raise ReservationConflict(
                        "Reserved operation has an unexpected dispatch timestamp."
                    )

                origin = normalize_datetime(
                    reservation.created_at,
                )

            elif previous_status == ReservationStatus.DISPATCHED:
                dispatched_at = reservation.dispatched_at

                if dispatched_at is None:
                    raise ReservationConflict("Dispatched operation has no dispatch timestamp.")

                origin = normalize_datetime(
                    dispatched_at,
                )

            else:
                raise ReservationConflict("Unsupported recovery state.")

            if now - origin < minimum_age:
                raise ReservationConflict("Reservation has not reached the minimum recovery age.")

            group_was_blocked = group.blocked

            if previous_status == ReservationStatus.RESERVED:
                reservation.status = ReservationStatus.CANCELLED.value

                disposition = RecoveryDisposition.CANCELLED

            else:
                reservation.status = ReservationStatus.FINALIZED.value

                reservation.actual_tokens = None

                group.blocked = True
                group.revision = revision

                disposition = RecoveryDisposition.FINALIZED_UNKNOWN

                self._audit(
                    session,
                    provider,
                    AuditAction.QUOTA_GROUP_BLOCKED,
                    {
                        "group_id": str(group.id),
                        "reservation_id": str(reservation.id),
                        "reserved_tokens": (reservation.reserved_tokens),
                        "accounted_tokens": (reservation.accounted_tokens),
                        "actual_tokens": None,
                        "reason": "recovered_unknown_usage",
                    },
                    model_id=model.id,
                )

            reservation.finalized_at = now

            self._audit(
                session,
                provider,
                AuditAction.RESERVATION_RECOVERED,
                {
                    "reservation_id": str(reservation.id),
                    "group_id": str(group.id),
                    "previous_status": previous_status.value,
                    "status": reservation.status,
                    "disposition": disposition.value,
                    "reserved_tokens": (reservation.reserved_tokens),
                    "accounted_tokens": (reservation.accounted_tokens),
                    "actual_tokens": reservation.actual_tokens,
                    "group_was_blocked": group_was_blocked,
                    "group_blocked": group.blocked,
                    "minimum_age_seconds": (command.minimum_age_seconds),
                    "offline_confirmed": command.confirm_offline,
                    "reference": command.reference,
                    "recovered_at": now.isoformat(),
                },
                model_id=model.id,
            )

            await session.flush()

            return RecoveryResult(
                disposition=disposition,
                record=record_to_domain(row),
            )
