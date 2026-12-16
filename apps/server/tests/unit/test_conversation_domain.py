from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from vaguito.modules.conversation.domain.entities import Conversation, ConversationMessage
from vaguito.modules.conversation.domain.enums import ConversationRole, ConversationStatus
from vaguito.modules.conversation.domain.exceptions import ConversationValidationError

NOW = datetime(2026, 12, 16, tzinfo=UTC)


def test_create() -> None:
    conversation = Conversation.create(now=NOW, system_instruction="Private instruction")
    assert conversation.status == ConversationStatus.ACTIVE
    assert conversation.revision == conversation.message_count == 0
    assert conversation.created_at == conversation.updated_at == NOW
    assert "Private instruction" not in repr(conversation)


def test_append_preserves_original_and_content() -> None:
    original = Conversation.create(now=NOW)
    updated, message = original.append(role=ConversationRole.USER, content=" hola ", now=NOW)
    assert original.revision == original.message_count == 0
    assert updated.revision == updated.message_count == message.sequence == 1
    assert updated.id == message.conversation_id == original.id
    assert message.content == " hola "
    assert " hola " not in repr(message)
    assert message.execution_id is None


def test_assistant_execution_link() -> None:
    original = Conversation.create(now=NOW)
    updated, first = original.append(role=ConversationRole.USER, content="Hola", now=NOW)
    execution_id = uuid4()
    final, second = updated.append(
        role=ConversationRole.ASSISTANT,
        content="Hola",
        now=NOW,
        execution_id=execution_id,
    )
    assert final.revision == final.message_count == 2
    assert second.sequence == first.sequence + 1
    assert second.id != first.id
    assert second.execution_id == execution_id


@pytest.mark.parametrize("content", ["", "  ", "\ud800"])
def test_invalid_content(content: str) -> None:
    with pytest.raises(ConversationValidationError):
        Conversation.create(now=NOW, system_instruction=content)
    with pytest.raises(ConversationValidationError):
        Conversation.create(now=NOW).append(role=ConversationRole.USER, content=content, now=NOW)


@pytest.mark.parametrize(
    "role,execution_id",
    [
        (ConversationRole.ASSISTANT, None),
        (ConversationRole.ASSISTANT, UUID(int=0)),
        (ConversationRole.USER, UUID(int=1)),
    ],
)
def test_invalid_execution_link(role: ConversationRole, execution_id: UUID | None) -> None:
    with pytest.raises(ConversationValidationError):
        Conversation.create(now=NOW).append(
            role=role,
            content="message",
            now=NOW,
            execution_id=execution_id,
        )


def test_archive() -> None:
    original = Conversation.create(now=NOW)
    archived = original.archive(now=NOW + timedelta(seconds=1))
    assert archived.status == ConversationStatus.ARCHIVED
    assert archived.revision == 1
    assert archived.message_count == 0
    with pytest.raises(ConversationValidationError):
        archived.append(role=ConversationRole.USER, content="test", now=NOW)
    with pytest.raises(ConversationValidationError):
        archived.archive(now=NOW)


def test_clock_rollback() -> None:
    conversation = Conversation.create(now=NOW)
    with pytest.raises(ConversationValidationError):
        conversation.append(role=ConversationRole.USER, content="test", now=NOW - timedelta(1))
    with pytest.raises(ConversationValidationError):
        conversation.archive(now=NOW - timedelta(1))


def test_normalizes_utc() -> None:
    local = NOW.astimezone(timezone(timedelta(hours=-3)))
    conversation = Conversation.create(now=local)
    assert conversation.created_at.tzinfo is UTC
    assert conversation.created_at == NOW


def test_rejects_naive_clock() -> None:
    with pytest.raises(ConversationValidationError):
        Conversation.create(now=NOW.replace(tzinfo=None))


def test_rejects_invalid_revision() -> None:
    conversation = Conversation.create(now=NOW)
    with pytest.raises(ConversationValidationError):
        replace(conversation, message_count=1)
    with pytest.raises(ConversationValidationError):
        replace(conversation, revision=-1)
    with pytest.raises(ConversationValidationError):
        replace(conversation, revision=True)


def test_rejects_nil_identity() -> None:
    with pytest.raises(ConversationValidationError):
        replace(Conversation.create(now=NOW), id=UUID(int=0))
    with pytest.raises(ConversationValidationError):
        ConversationMessage(
            conversation_id=UUID(int=0),
            sequence=1,
            role=ConversationRole.USER,
            content="test",
            created_at=NOW,
        )


def test_rejects_invalid_sequence() -> None:
    with pytest.raises(ConversationValidationError):
        ConversationMessage(
            conversation_id=uuid4(),
            sequence=0,
            role=ConversationRole.USER,
            content="test",
            created_at=NOW,
        )


def test_rejects_update_before_creation() -> None:
    with pytest.raises(ConversationValidationError):
        Conversation(created_at=NOW, updated_at=NOW - timedelta(1))
