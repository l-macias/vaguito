from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from vaguito.modules.conversation.application.context_builder import ContextBuilder
from vaguito.modules.conversation.domain.context_window import ContextLimits, select_context
from vaguito.modules.conversation.domain.entities import Conversation, ConversationMessage
from vaguito.modules.conversation.domain.enums import ConversationRole
from vaguito.modules.conversation.domain.exceptions import (
    ConversationConflictError,
    ConversationValidationError,
)
from vaguito.modules.conversation.domain.repositories import ConversationRepository

NOW = datetime(2026, 1, 1, tzinfo=UTC)
LIMITS = ContextLimits(
    max_messages=5,
    max_message_bytes=20,
    max_system_instruction_bytes=20,
    max_total_content_bytes=100,
)


def history() -> tuple[Conversation, tuple[ConversationMessage, ...]]:
    conversation = Conversation.create(now=NOW, system_instruction="sys")
    messages: list[ConversationMessage] = []
    for role, content in (
        (ConversationRole.USER, "old"),
        (ConversationRole.ASSISTANT, "reply"),
        (ConversationRole.USER, "new"),
        (ConversationRole.ASSISTANT, "answer"),
        (ConversationRole.USER, "é"),
    ):
        conversation, message = conversation.append(
            role=role,
            content=content,
            now=NOW,
            execution_id=uuid4() if role == ConversationRole.ASSISTANT else None,
        )
        messages.append(message)
    return conversation, tuple(messages)


def test_full_context() -> None:
    conversation, messages = history()
    result = select_context(conversation, messages, limits=LIMITS)
    assert result.messages == messages
    assert result.omitted_messages == 0
    assert result.content_bytes == 22
    assert "answer" not in repr(result)


@pytest.mark.parametrize("maximum, retained", [(1, 1), (2, 1), (3, 3), (4, 3), (5, 5)])
def test_message_bound(maximum: int, retained: int) -> None:
    conversation, messages = history()
    result = select_context(
        conversation, messages[-maximum:], limits=replace(LIMITS, max_messages=maximum)
    )
    assert result.messages == messages[-retained:]
    assert result.omitted_messages == 5 - retained


@pytest.mark.parametrize("budget, retained", [(5, 1), (13, 1), (14, 3), (22, 5)])
def test_utf8_budget(budget: int, retained: int) -> None:
    conversation, messages = history()
    result = select_context(
        conversation, messages, limits=replace(LIMITS, max_total_content_bytes=budget)
    )
    assert result.messages == messages[-retained:]
    assert result.content_bytes <= budget


@pytest.mark.parametrize(
    "limits",
    [
        replace(LIMITS, max_message_bytes=1),
        replace(LIMITS, max_system_instruction_bytes=2),
        replace(LIMITS, max_total_content_bytes=4),
    ],
)
def test_mandatory_content_cannot_be_truncated(limits: ContextLimits) -> None:
    conversation, messages = history()
    with pytest.raises(ConversationValidationError):
        select_context(conversation, messages, limits=limits)


def test_oversized_recent_pair_stops_selection() -> None:
    conversation, messages = history()
    result = select_context(conversation, messages, limits=replace(LIMITS, max_message_bytes=5))
    assert result.messages == messages[-1:]


def test_incomplete_turn_is_boundary() -> None:
    conversation, messages = history()
    modified = replace(messages[-2], role=ConversationRole.USER, execution_id=None)
    result = select_context(conversation, (*messages[:-2], modified, messages[-1]), limits=LIMITS)
    assert result.messages == messages[-1:]


def test_invalid_tail() -> None:
    conversation, messages = history()
    for invalid in (messages[:-1], tuple(reversed(messages)), (*messages[:-1], messages[0])):
        with pytest.raises(ConversationValidationError):
            select_context(conversation, invalid, limits=LIMITS)


def test_archived_rejected() -> None:
    conversation, messages = history()
    with pytest.raises(ConversationValidationError):
        select_context(conversation.archive(now=NOW), messages, limits=LIMITS)


def test_assistant_tail_rejected() -> None:
    conversation, messages = history()
    with pytest.raises(ConversationValidationError):
        select_context(replace(conversation, message_count=4), messages[:-1], limits=LIMITS)


async def test_builder_reads_bounded_revision_checked_page() -> None:
    conversation, messages = history()
    repository = AsyncMock(spec=ConversationRepository)
    repository.read_messages.return_value = messages[-3:]
    builder = ContextBuilder(repository=repository, limits=replace(LIMITS, max_messages=3))
    result = await builder.build(conversation)
    assert result.messages == messages[-3:]
    repository.read_messages.assert_awaited_once_with(
        conversation_id=conversation.id,
        before_sequence=None,
        limit=3,
        expected_revision=conversation.revision,
    )


async def test_builder_propagates_revision_conflict() -> None:
    conversation, _ = history()
    repository = AsyncMock(spec=ConversationRepository)
    repository.read_messages.side_effect = ConversationConflictError("Stale revision.")
    with pytest.raises(ConversationConflictError):
        await ContextBuilder(repository=repository, limits=LIMITS).build(conversation)
