from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from vaguito.modules.conversation.domain.exceptions import (
    ConversationConflictError,
    ConversationValidationError,
)
from vaguito.modules.conversation.domain.turns import Turn, TurnStatus
from vaguito.modules.conversation.domain.validation import (
    normalize_datetime,
    require_instance,
    validate_id,
    validate_integer,
)


class Evidence(StrEnum):
    ABSENT = "absent"
    RESERVED = "reserved"
    DISPATCHED = "dispatched"
    CANCELLED = "cancelled"
    KNOWN = "finalized_known"
    UNKNOWN = "finalized_unknown"
    INVALID = "inconsistent"


class RecoveryBlocked(ConversationConflictError):
    """Fixed, non-sensitive recovery diagnostics."""


@dataclass(frozen=True, slots=True)
class Inspection:
    turn: Turn
    evidence: Evidence
    provider: str | None
    resolution: Evidence | None
    last_activity: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class ResolveTurn:
    turn_id: UUID
    expected: Evidence
    confirm_offline: bool
    minimum_age_seconds: int = 300

    def __post_init__(self) -> None:
        validate_id(self.turn_id, "turn")
        validate_integer(self.minimum_age_seconds, "minimum age", minimum=60)
        require_instance(self.expected, Evidence, "evidence")
        if self.confirm_offline is not True:
            raise ConversationValidationError(
                "Explicit offline confirmation and evidence required."
            )

    def decide(self, snapshot: Inspection, now: datetime) -> Turn:
        turn = snapshot.turn
        now = normalize_datetime(now, "now")
        if turn.id != self.turn_id or snapshot.evidence != self.expected:
            raise RecoveryBlocked("La evidencia cambió. Consultá status.")
        if snapshot.evidence not in (
            Evidence.ABSENT,
            Evidence.CANCELLED,
            Evidence.KNOWN,
            Evidence.UNKNOWN,
        ):
            raise RecoveryBlocked(
                "Revisá y conciliá la reserva económica antes de cerrar el turno."
            )
        if (now - snapshot.last_activity).total_seconds() < self.minimum_age_seconds:
            raise RecoveryBlocked("Todavía no se alcanzó la antigüedad mínima.")
        if turn.status != TurnStatus.PENDING or snapshot.resolution is not None:
            raise RecoveryBlocked("El turno ya no está pendiente.")
        return replace(turn, status=TurnStatus.FAILED, updated_at=now)


class RecoveryRepository(Protocol):
    async def pending(self, limit: int) -> list[Inspection]: ...
    async def inspect(self, turn_id: UUID) -> Inspection: ...
    async def resolve(self, command: ResolveTurn) -> tuple[Inspection, bool]: ...
