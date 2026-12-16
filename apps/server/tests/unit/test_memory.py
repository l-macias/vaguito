from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from vaguito.modules.conversation.domain.context_window import ContextLimits, select_context
from vaguito.modules.conversation.domain.entities import Conversation
from vaguito.modules.conversation.domain.enums import ConversationRole
from vaguito.modules.conversation.domain.exceptions import ConversationValidationError
from vaguito.modules.memory.domain.entry import Entry, MemoryProblem, validate_selection

NOW = datetime(2026, 12, 16, tzinfo=UTC)


@pytest.mark.parametrize("key", ["", "A", "1nombre", "nombre completo", "extra\n", "a" * 49])
def test_key(key: str) -> None:
    with pytest.raises(MemoryProblem):
        Entry(key=key, value="dato", updated_at=NOW)


@pytest.mark.parametrize("value", ["", "  ", "a\nb", "\x00", "á" * 257, "\u202e", "\ud800"])
def test_value(value: str) -> None:
    with pytest.raises(MemoryProblem):
        Entry(key="color", value=value, updated_at=NOW)


def test_entry_utc_redaction_and_boundaries() -> None:
    entry = Entry(
        key="a" * 48, value="á" * 256, updated_at=NOW.astimezone(timezone(timedelta(hours=-3)))
    )
    assert entry.updated_at.tzinfo == UTC
    assert "á" not in repr(entry)
    with pytest.raises(MemoryProblem):
        Entry(key="x", value="dato", updated_at=NOW.replace(tzinfo=None))
    with pytest.raises(MemoryProblem):
        Entry(key="x", value="dato", updated_at=NOW, version=UUID(int=0))


def test_selection() -> None:
    versions = tuple(uuid4() for _ in range(8))
    validate_selection(versions)
    for invalid in ((), (*versions, uuid4()), (versions[0],) * 2, (UUID(int=0),)):
        with pytest.raises(MemoryProblem):
            validate_selection(invalid)


def test_prefix_reserves_exact_utf8_space_without_splitting_pairs() -> None:
    first, user = Conversation.create(now=NOW, system_instruction="s").append(
        role=ConversationRole.USER, content="a", now=NOW
    )
    second, assistant = first.append(
        role=ConversationRole.ASSISTANT, content="b", now=NOW, execution_id=uuid4()
    )
    current, last = second.append(role=ConversationRole.USER, content="c", now=NOW)

    def select(total: int, per_message: int = 3):
        return select_context(
            current,
            (user, assistant, last),
            user_prefix="é",
            limits=ContextLimits(
                max_messages=3,
                max_message_bytes=per_message,
                max_total_content_bytes=total,
                max_system_instruction_bytes=1,
            ),
        )

    assert select(6).content_bytes == 6
    window = select(5)
    assert window.messages == (last,) and window.content_bytes == 4
    assert window.omitted_messages == 2 and "é" not in repr(window)
    with pytest.raises(ConversationValidationError):
        select(3)
    with pytest.raises(ConversationValidationError):
        select(6, 2)
