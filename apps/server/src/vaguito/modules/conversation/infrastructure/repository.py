from dataclasses import replace
from typing import cast
from uuid import UUID

from sqlalchemy import and_, exists, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.conversation.domain.entities import Conversation, ConversationMessage
from vaguito.modules.conversation.domain.enums import ConversationStatus
from vaguito.modules.conversation.domain.exceptions import (
    ConversationConflictError,
    ConversationNotFoundError,
    ConversationValidationError,
)
from vaguito.modules.conversation.domain.validation import (
    require_instance,
    validate_id,
    validate_integer,
)
from vaguito.modules.conversation.infrastructure.history import History
from vaguito.modules.conversation.infrastructure.mappers import (
    conversation_to_domain,
    conversation_to_record,
    message_to_domain,
    message_to_record,
)
from vaguito.modules.conversation.infrastructure.models import (
    ConversationMessageRecord,
    ConversationRecord,
)
from vaguito.modules.conversation.infrastructure.turn_models import ConversationTurnRecord
from vaguito.modules.household.domain.access import Operation
from vaguito.modules.household.infrastructure.profile import PrivateProfile


def _validate_creation(conversation: Conversation) -> None:
    require_instance(conversation, Conversation, "conversation")
    if (
        conversation.status != ConversationStatus.ACTIVE
        or conversation.revision != 0
        or conversation.message_count != 0
        or conversation.created_at != conversation.updated_at
    ):
        raise ConversationValidationError("Only new empty conversations may be inserted.")


def validate_append(
    previous: Conversation, updated: Conversation, message: ConversationMessage
) -> None:
    require_instance(previous, Conversation, "previous conversation")
    require_instance(updated, Conversation, "updated conversation")
    require_instance(message, ConversationMessage, "message")
    if (
        previous.status != ConversationStatus.ACTIVE
        or message.conversation_id != previous.id
        or message.sequence != previous.message_count + 1
        or message.created_at < previous.updated_at
    ):
        raise ConversationValidationError("Invalid message transition.")
    expected = replace(
        previous,
        updated_at=message.created_at,
        revision=previous.revision + 1,
        message_count=message.sequence,
    )
    if updated != expected:
        raise ConversationValidationError("Invalid conversation transition.")


async def compare_and_update(
    session: AsyncSession,
    previous: Conversation,
    updated: Conversation,
    *,
    history: History,
    pending_turn_id: UUID | None = None,
) -> None:
    pending = exists().where(
        ConversationTurnRecord.conversation_id == ConversationRecord.id,
        ConversationTurnRecord.status == "pending",
    )
    guard = (
        ~pending
        if pending_turn_id is None
        else pending.where(ConversationTurnRecord.id == pending_turn_id)
    )
    statement = (
        update(ConversationRecord)
        .where(
            guard,
            history.includes(ConversationRecord.id),
            ConversationRecord.id == previous.id,
            ConversationRecord.revision == previous.revision,
            ConversationRecord.status == previous.status.value,
            ConversationRecord.message_count == previous.message_count,
            ConversationRecord.system_instruction == previous.system_instruction,
            ConversationRecord.created_at == previous.created_at,
            ConversationRecord.updated_at == previous.updated_at,
        )
        .values(
            status=updated.status.value,
            revision=updated.revision,
            message_count=updated.message_count,
            updated_at=updated.updated_at,
        )
        .returning(ConversationRecord.id)
    )
    result = await session.execute(statement)
    if result.scalar_one_or_none() is None:
        existing = await session.scalar(
            select(ConversationRecord.id).where(
                ConversationRecord.id == previous.id, history.includes(ConversationRecord.id)
            )
        )
        if existing is None:
            raise ConversationNotFoundError("Conversation does not exist.")
        raise ConversationConflictError("Conversation state has changed or a turn is pending.")


class SQLAlchemyConversationRepository:
    """Atomic optimistic writes and single-statement revision-checked reads."""

    def __init__(
        self, database: Database, *, max_page_size: int, profile: PrivateProfile | None = None
    ) -> None:
        validate_integer(max_page_size, "maximum page size", minimum=1)
        self._history = History(database, profile)
        self._max_page_size = max_page_size

    async def create(self, conversation: Conversation) -> None:
        _validate_creation(conversation)
        try:
            async with self._history.session(Operation.CHANGE) as session:
                session.add(conversation_to_record(conversation))
                await session.flush()
                self._history.attach(session, conversation.id)
        except IntegrityError:
            raise ConversationConflictError(
                "Conversation identity or integrity conflict."
            ) from None

    async def get(self, conversation_id: UUID) -> Conversation:
        validate_id(conversation_id, "conversation id")
        async with self._history.session() as session:
            record = await session.scalar(
                select(ConversationRecord).where(
                    ConversationRecord.id == conversation_id,
                    self._history.includes(ConversationRecord.id),
                )
            )
            if record is None:
                raise ConversationNotFoundError("Conversation does not exist.")
            return conversation_to_domain(record)

    async def append_message(
        self, *, previous: Conversation, updated: Conversation, message: ConversationMessage
    ) -> None:
        validate_append(previous, updated, message)
        try:
            async with self._history.session(Operation.CHANGE) as session:
                await compare_and_update(session, previous, updated, history=self._history)
                session.add(message_to_record(message))
                await session.flush()
        except IntegrityError:
            raise ConversationConflictError("Message identity or integrity conflict.") from None

    async def archive(self, *, previous: Conversation, updated: Conversation) -> None:
        require_instance(previous, Conversation, "previous conversation")
        require_instance(updated, Conversation, "updated conversation")
        if updated != previous.archive(now=updated.updated_at):
            raise ConversationValidationError("Invalid archive transition.")
        async with self._history.session(Operation.CHANGE) as session:
            await compare_and_update(session, previous, updated, history=self._history)

    async def read_messages(
        self,
        *,
        conversation_id: UUID,
        before_sequence: int | None,
        limit: int,
        expected_revision: int,
    ) -> tuple[ConversationMessage, ...]:
        validate_id(conversation_id, "conversation id")
        validate_integer(limit, "page size", minimum=1)
        validate_integer(expected_revision, "expected revision", minimum=0)
        if limit > self._max_page_size:
            raise ConversationValidationError("Page size exceeds the configured maximum.")
        if before_sequence is not None:
            validate_integer(before_sequence, "before sequence", minimum=1)

        # One SELECT provides a consistent snapshot even with SQLite legacy
        # transaction control. The outer join retains empty conversations/pages.
        join_condition: ColumnElement[bool] = (
            ConversationMessageRecord.conversation_id == ConversationRecord.id
        )
        if before_sequence is not None:
            join_condition = and_(
                join_condition, ConversationMessageRecord.sequence < before_sequence
            )
        statement = (
            select(ConversationRecord.revision, ConversationMessageRecord)
            .select_from(ConversationRecord)
            .outerjoin(ConversationMessageRecord, join_condition)
            .where(
                ConversationRecord.id == conversation_id,
                self._history.includes(ConversationRecord.id),
            )
            .order_by(ConversationMessageRecord.sequence.desc())
            .limit(limit)
        )
        async with self._history.session() as session:
            rows = (await session.execute(statement)).all()
            if not rows:
                raise ConversationNotFoundError("Conversation does not exist.")
            if rows[0][0] != expected_revision:
                raise ConversationConflictError("Conversation state has changed.")
            records = cast(
                "tuple[ConversationMessageRecord | None, ...]",
                tuple(row[1] for row in reversed(rows)),
            )
            return tuple(message_to_domain(record) for record in records if record is not None)
