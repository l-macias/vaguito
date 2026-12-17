from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from uuid import UUID

from sqlalchemy import select

from vaguito.infrastructure.database.engine import Database
from vaguito.infrastructure.database.ownership import ExecutionBusyError
from vaguito.modules.ai.infrastructure.models import AIModel, AIProvider
from vaguito.modules.ai.infrastructure.models.economics import AIUsageReservation
from vaguito.modules.conversation.application.turn_service import utc_now
from vaguito.modules.conversation.domain.exceptions import ConversationValidationError
from vaguito.modules.conversation.domain.recovery import (
    Evidence,
    Inspection,
    RecoveryBlocked,
    ResolveTurn,
)
from vaguito.modules.conversation.domain.turns import Turn, TurnNotFoundError, TurnStatus
from vaguito.modules.conversation.domain.validation import validate_id, validate_integer
from vaguito.modules.conversation.infrastructure.history import History
from vaguito.modules.conversation.infrastructure.mappers import read_utc
from vaguito.modules.conversation.infrastructure.models import (
    ConversationMessageRecord,
    ConversationRecord,
)
from vaguito.modules.conversation.infrastructure.turn_models import ConversationTurnRecord as Row
from vaguito.modules.conversation.infrastructure.turn_models import TurnResolutionRecord
from vaguito.modules.conversation.infrastructure.turn_repository import (
    transition_pending,
    turn_to_domain,
)
from vaguito.modules.household.domain.access import Operation
from vaguito.modules.household.infrastructure.profile import PrivateProfile


def _classify(turn: Turn, ledger: AIUsageReservation) -> tuple[Evidence, datetime]:
    created = read_utc(ledger.created_at)
    sent = read_utc(ledger.dispatched_at) if ledger.dispatched_at else None
    end = read_utc(ledger.finalized_at) if ledger.finalized_at else None
    actual = ledger.actual_tokens
    if (
        ledger.mode != "inference"
        or ledger.operation != "generate_content"
        or created < turn.created_at
        or read_utc(ledger.accounted_at) != (sent or created)
        or (sent is not None and sent < created)
        or (end is not None and end < (sent or created))
        or ledger.accounted_tokens < max(ledger.reserved_tokens, actual or 0)
    ):
        return Evidence.INVALID, created
    match ledger.status, sent, end, actual:
        case "reserved", None, None, None:
            return Evidence.RESERVED, created
        case "dispatched", datetime(), None, None:
            return Evidence.DISPATCHED, sent
        case "cancelled", None, datetime(), None:
            return Evidence.CANCELLED, end
        case "finalized", datetime(), datetime(), _:
            return (Evidence.UNKNOWN if actual is None else Evidence.KNOWN), end
        case _:
            return Evidence.INVALID, created


def _inspect(
    row: Row,
    ledger: AIUsageReservation | None,
    provider: str | None,
    audit: TurnResolutionRecord | None,
) -> Inspection:
    turn = turn_to_domain(row)
    evidence, last = _classify(turn, ledger) if ledger else (Evidence.ABSENT, turn.updated_at)
    if ledger and provider is None:
        evidence = Evidence.INVALID
    return Inspection(
        turn,
        evidence,
        provider,
        Evidence(audit.evidence) if audit else None,
        max(last, turn.updated_at),
    )


_QUERY = (
    select(Row, AIUsageReservation, AIProvider.slug, TurnResolutionRecord)
    .select_from(Row)
    .outerjoin(AIUsageReservation, AIUsageReservation.id == Row.id)
    .outerjoin(AIModel, AIModel.id == AIUsageReservation.model_id)
    .outerjoin(AIProvider, AIProvider.id == AIModel.provider_id)
    .outerjoin(TurnResolutionRecord, TurnResolutionRecord.turn_id == Row.id)
)


class SQLAlchemyTurnRecovery:
    def __init__(
        self,
        database: Database,
        *,
        profile: PrivateProfile | None = None,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._history = History(database, profile)
        self._query = _QUERY.where(self._history.includes(Row.conversation_id, recovery=True))
        self._database = database
        self._clock = clock

    async def pending(self, limit: int) -> list[Inspection]:
        validate_integer(limit, "limit", minimum=1)
        if limit > 100:
            raise ConversationValidationError("Maximum page size is 100.")
        query = (
            self._query.where(Row.status == "pending").order_by(Row.created_at, Row.id).limit(limit)
        )
        async with self._history.session() as session:
            return [
                _inspect(row[0], row[1], row[2], row[3]) for row in (await session.execute(query))
            ]

    async def inspect(self, turn_id: UUID) -> Inspection:
        validate_id(turn_id, "turn")
        async with self._history.session() as session:
            row = (await session.execute(self._query.where(Row.id == turn_id))).one_or_none()
            if row is None:
                raise TurnNotFoundError
            return _inspect(row[0], row[1], row[2], row[3])

    async def resolve(self, command: ResolveTurn) -> tuple[Inspection, bool]:
        async with self._history.session(Operation.CHANGE) as session:
            row = (
                await session.execute(self._query.where(Row.id == command.turn_id))
            ).one_or_none()
            if row is None:
                raise TurnNotFoundError
            snapshot = _inspect(row[0], row[1], row[2], row[3])
            turn = snapshot.turn
            if turn.status != TurnStatus.PENDING:
                return snapshot, False
            try:
                with self._database.execution_guard(turn.id):
                    failed = command.decide(snapshot, self._clock())
                    tail = await session.get(ConversationMessageRecord, turn.user_message_id)
                    conversation = await session.get(ConversationRecord, turn.conversation_id)
                    used = await session.scalar(
                        select(ConversationMessageRecord.id).where(
                            ConversationMessageRecord.execution_id == turn.id
                        )
                    )
                    if (
                        conversation is None
                        or conversation.status != "active"
                        or tail is None
                        or tail.conversation_id != turn.conversation_id
                        or tail.role != "user"
                        or tail.sequence != conversation.message_count
                        or used is not None
                        or read_utc(tail.created_at) != turn.created_at
                    ):
                        raise RecoveryBlocked("El historial no coincide con el turno.")
                    await transition_pending(session, turn, failed)
                    session.add(
                        TurnResolutionRecord(
                            turn_id=turn.id,
                            evidence=snapshot.evidence.value,
                            resolved_at=failed.updated_at,
                        )
                    )
                    await session.flush()
            except ExecutionBusyError:
                raise RecoveryBlocked("Ejecución activa o bloqueo local no disponible.") from None
            return replace(
                snapshot, turn=failed, resolution=snapshot.evidence, last_activity=failed.updated_at
            ), True
