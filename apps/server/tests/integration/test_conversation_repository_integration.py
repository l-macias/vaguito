import asyncio
from collections.abc import AsyncGenerator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import uuid4

import pytest
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.conversation.domain.entities import Conversation
from vaguito.modules.conversation.domain.enums import ConversationRole
from vaguito.modules.conversation.domain.exceptions import (
    ConversationConflictError,
    ConversationNotFoundError,
    ConversationValidationError,
)
from vaguito.modules.conversation.domain.repositories import ConversationRepository
from vaguito.modules.conversation.infrastructure.repository import SQLAlchemyConversationRepository

NOW = datetime(2026, 12, 16, 12, 0, 0, 123456, tzinfo=UTC)


@pytest.fixture
async def repository(migrated_database: None) -> AsyncGenerator[ConversationRepository, None]:
    database = Database(get_settings().database_url)
    try:
        yield SQLAlchemyConversationRepository(database, max_page_size=3)
    finally:
        await database.close()


async def test_create_and_duplicate(repository: ConversationRepository) -> None:
    conversation = Conversation.create(now=NOW, system_instruction="  contexto ñ  ")
    await repository.create(conversation)
    assert await repository.get(conversation.id) == conversation
    with pytest.raises(ConversationConflictError):
        await repository.create(conversation)


async def test_missing_conversation(repository: ConversationRepository) -> None:
    conversation = Conversation.create(now=NOW)
    updated, message = conversation.append(role=ConversationRole.USER, content="hola", now=NOW)
    with pytest.raises(ConversationNotFoundError):
        await repository.get(conversation.id)
    with pytest.raises(ConversationNotFoundError):
        await repository.append_message(previous=conversation, updated=updated, message=message)
    with pytest.raises(ConversationNotFoundError):
        await repository.archive(previous=conversation, updated=conversation.archive(now=NOW))
    with pytest.raises(ConversationNotFoundError):
        await repository.read_messages(
            conversation_id=conversation.id, before_sequence=None, limit=1, expected_revision=0
        )


async def test_pagination_and_archive(repository: ConversationRepository) -> None:
    current = Conversation.create(now=NOW)
    await repository.create(current)
    assert (
        await repository.read_messages(
            conversation_id=current.id, before_sequence=None, limit=3, expected_revision=0
        )
        == ()
    )
    for number in range(1, 6):
        updated, message = current.append(
            role=ConversationRole.USER,
            content=f"mensaje {number}",
            now=NOW + timedelta(seconds=number),
        )
        await repository.append_message(previous=current, updated=updated, message=message)
        current = updated
    latest = await repository.read_messages(
        conversation_id=current.id, before_sequence=None, limit=3, expected_revision=5
    )
    older = await repository.read_messages(
        conversation_id=current.id, before_sequence=latest[0].sequence, limit=3, expected_revision=5
    )
    assert [m.sequence for m in older + latest] == [1, 2, 3, 4, 5]
    assert all(m.created_at.tzinfo == UTC for m in older + latest)
    assert (
        await repository.read_messages(
            conversation_id=current.id, before_sequence=1, limit=3, expected_revision=5
        )
        == ()
    )
    archived = current.archive(now=current.updated_at)
    await repository.archive(previous=current, updated=archived)
    assert await repository.get(current.id) == archived
    with pytest.raises(ConversationConflictError):
        await repository.read_messages(
            conversation_id=current.id, before_sequence=1, limit=3, expected_revision=5
        )
    assert (
        await repository.read_messages(
            conversation_id=current.id, before_sequence=None, limit=3, expected_revision=6
        )
        == latest
    )


@pytest.mark.parametrize(
    "limit,cursor,revision", [(0, None, 0), (4, None, 0), (1, 0, 0), (1, None, -1)]
)
async def test_invalid_bounds(
    repository: ConversationRepository, limit: int, cursor: int | None, revision: int
) -> None:
    conversation = Conversation.create(now=NOW)
    await repository.create(conversation)
    with pytest.raises(ConversationValidationError):
        await repository.read_messages(
            conversation_id=conversation.id,
            before_sequence=cursor,
            limit=limit,
            expected_revision=revision,
        )


async def test_stale_and_forged_previous(repository: ConversationRepository) -> None:
    original = Conversation.create(now=NOW, system_instruction="original")
    await repository.create(original)
    forged = replace(original, system_instruction="changed")
    updated, message = forged.append(role=ConversationRole.USER, content="hola", now=NOW)
    with pytest.raises(ConversationConflictError):
        await repository.append_message(previous=forged, updated=updated, message=message)
    updated, message = original.append(role=ConversationRole.USER, content="hola", now=NOW)
    await repository.append_message(previous=original, updated=updated, message=message)
    with pytest.raises(ConversationConflictError):
        await repository.archive(previous=original, updated=original.archive(now=NOW))
    assert await repository.get(original.id) == updated


@pytest.mark.parametrize("kind", ["sequence", "owner", "instruction", "revision", "clock"])
async def test_invalid_append_transition(repository: ConversationRepository, kind: str) -> None:
    original = Conversation.create(now=NOW)
    await repository.create(original)
    updated, message = original.append(role=ConversationRole.USER, content="hola", now=NOW)
    match kind:
        case "sequence":
            message = replace(message, sequence=2)
        case "owner":
            message = replace(message, conversation_id=uuid4())
        case "instruction":
            updated = replace(updated, system_instruction="changed")
        case "revision":
            updated = replace(updated, revision=2)
        case "clock":
            message = replace(message, created_at=NOW - timedelta(seconds=1))
        case _:
            raise AssertionError(f"Unexpected transition case: {kind}")
    with pytest.raises(ConversationValidationError):
        await repository.append_message(previous=original, updated=updated, message=message)
    assert await repository.get(original.id) == original


@pytest.mark.parametrize("kind", ["message", "execution"])
async def test_duplicate_rolls_back_revision(repository: ConversationRepository, kind: str) -> None:
    first = Conversation.create(now=NOW)
    second = Conversation.create(now=NOW)
    await repository.create(first)
    await repository.create(second)
    execution_id = uuid4()
    updated, message = first.append(
        role=ConversationRole.ASSISTANT, content="uno", now=NOW, execution_id=execution_id
    )
    await repository.append_message(previous=first, updated=updated, message=message)
    next_state, duplicate = second.append(
        role=ConversationRole.ASSISTANT,
        content="dos",
        now=NOW,
        execution_id=execution_id if kind == "execution" else uuid4(),
    )
    if kind == "message":
        duplicate = replace(duplicate, id=message.id)
    with pytest.raises(ConversationConflictError):
        await repository.append_message(previous=second, updated=next_state, message=duplicate)
    assert await repository.get(second.id) == second
    assert (
        await repository.read_messages(
            conversation_id=second.id, before_sequence=None, limit=3, expected_revision=0
        )
        == ()
    )


async def test_concurrent_writers(repository: ConversationRepository) -> None:
    original = Conversation.create(now=NOW)
    await repository.create(original)

    async def append(content: str) -> None:
        updated, message = original.append(role=ConversationRole.USER, content=content, now=NOW)
        await repository.append_message(previous=original, updated=updated, message=message)

    results = await asyncio.gather(append("first"), append("second"), return_exceptions=True)
    assert sum(result is None for result in results) == 1
    assert sum(isinstance(result, ConversationConflictError) for result in results) == 1
    current = await repository.get(original.id)
    assert current.revision == current.message_count == 1
    messages = await repository.read_messages(
        conversation_id=original.id, before_sequence=None, limit=3, expected_revision=1
    )
    assert len(messages) == 1


async def test_invalid_create_and_archive(repository: ConversationRepository) -> None:
    original = Conversation.create(now=NOW)
    archived = original.archive(now=NOW)
    with pytest.raises(ConversationValidationError):
        await repository.create(archived)
    await repository.create(original)
    with pytest.raises(ConversationValidationError):
        await repository.archive(previous=original, updated=replace(archived, revision=2))
    await repository.archive(previous=original, updated=archived)
    with pytest.raises(ConversationValidationError):
        await repository.archive(previous=archived, updated=archived)


async def test_invalid_runtime_limit(repository: ConversationRepository) -> None:
    with pytest.raises(ConversationValidationError):
        await repository.read_messages(
            conversation_id=uuid4(),
            before_sequence=None,
            limit=cast(int, True),
            expected_revision=0,
        )
