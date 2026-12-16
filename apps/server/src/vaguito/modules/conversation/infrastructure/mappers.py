from datetime import UTC, datetime

from vaguito.modules.conversation.domain.entities import Conversation, ConversationMessage
from vaguito.modules.conversation.domain.enums import ConversationRole, ConversationStatus
from vaguito.modules.conversation.infrastructure.models import (
    ConversationMessageRecord,
    ConversationRecord,
)


def _read_utc(value: datetime) -> datetime:
    # SQLite returns naive timestamps even with DateTime(timezone=True).
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def conversation_to_record(value: Conversation) -> ConversationRecord:
    return ConversationRecord(
        id=value.id,
        system_instruction=value.system_instruction,
        status=value.status.value,
        revision=value.revision,
        message_count=value.message_count,
        created_at=value.created_at,
        updated_at=value.updated_at,
    )


def conversation_to_domain(record: ConversationRecord) -> Conversation:
    return Conversation(
        id=record.id,
        system_instruction=record.system_instruction,
        status=ConversationStatus(record.status),
        revision=record.revision,
        message_count=record.message_count,
        created_at=_read_utc(record.created_at),
        updated_at=_read_utc(record.updated_at),
    )


def message_to_record(value: ConversationMessage) -> ConversationMessageRecord:
    return ConversationMessageRecord(
        id=value.id,
        conversation_id=value.conversation_id,
        sequence=value.sequence,
        role=value.role.value,
        content=value.content,
        created_at=value.created_at,
        execution_id=value.execution_id,
    )


def message_to_domain(record: ConversationMessageRecord) -> ConversationMessage:
    return ConversationMessage(
        id=record.id,
        conversation_id=record.conversation_id,
        sequence=record.sequence,
        role=ConversationRole(record.role),
        content=record.content,
        created_at=_read_utc(record.created_at),
        execution_id=record.execution_id,
    )
