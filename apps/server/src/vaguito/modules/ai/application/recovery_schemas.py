from datetime import datetime
from uuid import UUID

from vaguito.modules.ai.application.schemas import CatalogOutput
from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    ExecutionMode,
    ReservationStatus,
)
from vaguito.modules.ai.domain.recovery import RecoveryDisposition


class UsageReservationOutput(CatalogOutput):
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


class ReservationRecordOutput(CatalogOutput):
    provider_slug: str
    external_id: str
    group_slug: str
    reservation: UsageReservationOutput


class RecoveryResultOutput(CatalogOutput):
    disposition: RecoveryDisposition
    changed: bool
    record: ReservationRecordOutput
