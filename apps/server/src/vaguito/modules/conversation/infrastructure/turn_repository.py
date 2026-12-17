from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.infrastructure.database.engine import Database
from vaguito.infrastructure.database.ownership import ExecutionBusyError
from vaguito.modules.ai.infrastructure.models.economics import AIUsageReservation
from vaguito.modules.conversation.domain.entities import Conversation, ConversationMessage
from vaguito.modules.conversation.domain.enums import ConversationRole
from vaguito.modules.conversation.domain.exceptions import (
    ConversationConflictError,
    ConversationValidationError,
)
from vaguito.modules.conversation.domain.turns import Turn, TurnNotFoundError, TurnStatus
from vaguito.modules.conversation.domain.validation import (
    normalize_datetime,
    validate_id,
    validate_integer,
)
from vaguito.modules.conversation.infrastructure.history import History
from vaguito.modules.conversation.infrastructure.mappers import message_to_record, read_utc
from vaguito.modules.conversation.infrastructure.models import ConversationMessageRecord
from vaguito.modules.conversation.infrastructure.repository import (
    compare_and_update,
    validate_append,
)
from vaguito.modules.conversation.infrastructure.turn_models import ConversationTurnRecord
from vaguito.modules.household.domain.access import Operation
from vaguito.modules.household.infrastructure.profile import PrivateProfile


def turn_to_domain(record: ConversationTurnRecord) -> Turn:
    return Turn(
        id=record.id,
        conversation_id=record.conversation_id,
        user_message_id=record.user_message_id,
        assistant_message_id=record.assistant_message_id,
        status=TurnStatus(record.status),
        created_at=read_utc(record.created_at),
        updated_at=read_utc(record.updated_at),
    )


async def transition_pending(session: AsyncSession, before: Turn, after: Turn) -> None:
    statement = (
        update(ConversationTurnRecord)
        .where(
            ConversationTurnRecord.id == before.id,
            ConversationTurnRecord.conversation_id == before.conversation_id,
            ConversationTurnRecord.user_message_id == before.user_message_id,
            ConversationTurnRecord.created_at == before.created_at,
            ConversationTurnRecord.updated_at == before.updated_at,
            ConversationTurnRecord.status == TurnStatus.PENDING.value,
        )
        .values(
            status=after.status.value,
            updated_at=after.updated_at,
            assistant_message_id=after.assistant_message_id,
        )
        .returning(ConversationTurnRecord.id)
    )
    result = await session.execute(statement)
    if result.scalar_one_or_none() is None:
        raise ConversationConflictError("Turn is no longer pending.")


class SQLAlchemyTurnRepository:
    def __init__(self, database: Database, *, profile: PrivateProfile | None = None) -> None:
        self._history = History(database, profile)
        self._database = database

    @contextmanager
    def ownership(self, turn_id: UUID) -> Generator[None]:
        try:
            with self._database.execution_guard(turn_id):
                yield
        except ExecutionBusyError:
            raise ConversationConflictError("Execution ownership unavailable.") from None

    async def begin(
        self,
        *,
        previous: Conversation,
        updated: Conversation,
        user: ConversationMessage,
        turn: Turn,
    ) -> None:
        validate_append(previous, updated, user)
        if (
            user.role != ConversationRole.USER
            or turn.status != TurnStatus.PENDING
            or turn.conversation_id != updated.id
            or turn.user_message_id != user.id
            or turn.created_at != user.created_at
            or turn.updated_at != turn.created_at
        ):
            raise ConversationValidationError("Invalid turn claim.")
        try:
            async with self._history.session(Operation.CHANGE) as session:
                await compare_and_update(session, previous, updated, history=self._history)
                if await session.get(AIUsageReservation, turn.id) is not None:
                    raise ConversationConflictError("Execution identity already exists.")
                used = await session.scalar(
                    select(ConversationMessageRecord.id).where(
                        ConversationMessageRecord.execution_id == turn.id
                    )
                )
                if used is not None:
                    raise ConversationConflictError("Execution identity already exists.")
                session.add(message_to_record(user))
                await session.flush()
                session.add(
                    ConversationTurnRecord(
                        id=turn.id,
                        conversation_id=turn.conversation_id,
                        user_message_id=turn.user_message_id,
                        status=turn.status.value,
                        created_at=turn.created_at,
                        updated_at=turn.updated_at,
                    )
                )
                await session.flush()
        except IntegrityError:
            raise ConversationConflictError("Turn identity or integrity conflict.") from None

    async def complete(
        self,
        *,
        previous: Conversation,
        updated: Conversation,
        assistant: ConversationMessage,
        turn: Turn,
        actual_tokens: int,
    ) -> Turn:
        validate_append(previous, updated, assistant)
        validate_integer(actual_tokens, "actual tokens", minimum=0)
        if (
            turn.status != TurnStatus.PENDING
            or turn.conversation_id != previous.id
            or assistant.role != ConversationRole.ASSISTANT
            or assistant.execution_id != turn.id
        ):
            raise ConversationValidationError("Invalid turn completion.")
        completed = replace(
            turn,
            status=TurnStatus.COMPLETED,
            updated_at=assistant.created_at,
            assistant_message_id=assistant.id,
        )
        try:
            async with self._database.session() as session, session.begin():
                await compare_and_update(
                    session, previous, updated, pending_turn_id=turn.id, history=self._history
                )
                user = await session.get(ConversationMessageRecord, turn.user_message_id)
                if (
                    user is None
                    or user.conversation_id != previous.id
                    or user.sequence != previous.message_count
                    or user.role != ConversationRole.USER.value
                    or read_utc(user.created_at) != turn.created_at
                ):
                    raise ConversationConflictError("Claimed user message is not the current tail.")
                ledger = await session.get(AIUsageReservation, turn.id)
                if (
                    ledger is None
                    or ledger.status != "finalized"
                    or ledger.mode != "inference"
                    or ledger.operation != "generate_content"
                    or ledger.actual_tokens != actual_tokens
                    or ledger.accounted_tokens < max(ledger.reserved_tokens, actual_tokens)
                    or ledger.dispatched_at is None
                    or ledger.finalized_at is None
                    or not (
                        turn.created_at
                        <= read_utc(ledger.created_at)
                        <= read_utc(ledger.dispatched_at)
                        <= read_utc(ledger.finalized_at)
                        <= assistant.created_at
                    )
                ):
                    raise ConversationConflictError("No matching finalized inference reservation.")
                session.add(message_to_record(assistant))
                await session.flush()
                await transition_pending(session, turn, completed)
        except IntegrityError:
            raise ConversationConflictError("Turn completion integrity conflict.") from None
        return completed

    async def fail(self, *, turn: Turn, now: datetime) -> Turn:
        if turn.status != TurnStatus.PENDING:
            raise ConversationValidationError("Only pending turns may fail.")
        failed = replace(turn, status=TurnStatus.FAILED, updated_at=normalize_datetime(now, "now"))
        async with self._database.session() as session, session.begin():
            owned = await session.scalar(
                select(ConversationTurnRecord.id).where(
                    ConversationTurnRecord.id == turn.id,
                    self._history.includes(ConversationTurnRecord.conversation_id),
                )
            )
            if owned is None:
                raise TurnNotFoundError("Turn does not exist.")
            # Fail closed even if a caller incorrectly asserts pre-dispatch rejection.
            if await session.get(AIUsageReservation, turn.id) is not None:
                raise ConversationConflictError("Turn has an execution reservation.")
            await transition_pending(session, turn, failed)
        return failed

    async def get(self, turn_id: UUID) -> Turn:
        validate_id(turn_id, "turn id")
        async with self._history.session() as session:
            record = await session.scalar(
                select(ConversationTurnRecord).where(
                    ConversationTurnRecord.id == turn_id,
                    self._history.includes(ConversationTurnRecord.conversation_id),
                )
            )
            if record is None:
                raise TurnNotFoundError("Turn does not exist.")
            return turn_to_domain(record)
