from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from vaguito.modules.conversation.domain.entities import Conversation
from vaguito.modules.conversation.domain.enums import ConversationRole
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

NOW = datetime(2026, 12, 16, 12, 0, 0, 123456, tzinfo=UTC)


async def test_conversation_roundtrip(catalog_session: AsyncSession) -> None:
    conversation = Conversation.create(
        now=NOW.astimezone(timezone(timedelta(hours=-3))),
        system_instruction="  instrucciones ñ  ",
    )
    updated, user = conversation.append(role=ConversationRole.USER, content="  Hola 👋  ", now=NOW)
    updated, assistant = updated.append(
        role=ConversationRole.ASSISTANT, content="Respuesta", now=NOW, execution_id=uuid4()
    )
    archived = updated.archive(now=NOW + timedelta(seconds=1))
    catalog_session.add(conversation_to_record(archived))
    await catalog_session.flush()
    catalog_session.add_all([message_to_record(user), message_to_record(assistant)])
    await catalog_session.commit()
    catalog_session.expunge_all()
    record = await catalog_session.get(ConversationRecord, archived.id)
    assert record is not None
    assert conversation_to_domain(record) == archived
    for message in (user, assistant):
        item = await catalog_session.get(ConversationMessageRecord, message.id)
        assert item is not None
        assert message_to_domain(item) == message
        assert message_to_domain(item).created_at.tzinfo == UTC


@pytest.mark.parametrize(
    "kind",
    [
        "orphan",
        "sequence",
        "execution",
        "role",
        "missing_execution",
        "user_execution",
        "zero_sequence",
    ],
)
async def test_message_constraints(catalog_session: AsyncSession, kind: str) -> None:
    conversation = Conversation.create(now=NOW)
    catalog_session.add(conversation_to_record(conversation))
    await catalog_session.flush()
    execution_id = uuid4()
    catalog_session.add(
        ConversationMessageRecord(
            conversation_id=conversation.id,
            sequence=1,
            role="assistant",
            content="first",
            created_at=NOW,
            execution_id=execution_id,
        )
    )
    await catalog_session.commit()
    record = ConversationMessageRecord(
        conversation_id=conversation.id,
        sequence=2,
        role="user",
        content="second",
        created_at=NOW,
        execution_id=None,
    )
    match kind:
        case "orphan":
            record.conversation_id = uuid4()
        case "sequence":
            record.sequence = 1
        case "execution":
            record.role = "assistant"
            record.execution_id = execution_id
        case "role":
            record.role = "system"
        case "missing_execution":
            record.role = "assistant"
        case "user_execution":
            record.execution_id = uuid4()
        case "zero_sequence":
            record.sequence = 0
        case _:
            raise AssertionError("Unexpected test case")
    catalog_session.add(record)
    with pytest.raises(IntegrityError):
        await catalog_session.flush()
    await catalog_session.rollback()


@pytest.mark.parametrize("kind", ["status", "revision", "negative_count", "timestamps"])
async def test_conversation_constraints(catalog_session: AsyncSession, kind: str) -> None:
    record = conversation_to_record(Conversation.create(now=NOW))
    match kind:
        case "status":
            record.status = "unknown"
        case "revision":
            record.message_count = 1
        case "negative_count":
            record.message_count = -1
        case "timestamps":
            record.updated_at = NOW - timedelta(seconds=1)
        case _:
            raise AssertionError("Unexpected test case")
    catalog_session.add(record)
    with pytest.raises(IntegrityError):
        await catalog_session.flush()
    await catalog_session.rollback()
