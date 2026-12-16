import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from vaguito.modules.conversation.domain.exceptions import ConversationValidationError
from vaguito.modules.conversation.domain.turns import GeneratedReply, Turn, TurnCommand, TurnStatus

NOW = datetime(2026, 12, 16, tzinfo=UTC)


def pending() -> Turn:
    return Turn(
        id=uuid4(),
        conversation_id=uuid4(),
        user_message_id=uuid4(),
        created_at=NOW,
        updated_at=NOW,
    )


class TestConversationTurnDomain(unittest.TestCase):
    def test_non_completed_cannot_have_assistant(self) -> None:
        for status in (TurnStatus.PENDING, TurnStatus.FAILED):
            with self.subTest(status=status), self.assertRaises(ConversationValidationError):
                replace(pending(), status=status, assistant_message_id=uuid4())

    def test_completed_requires_distinct_assistant(self) -> None:
        turn = pending()
        with self.assertRaises(ConversationValidationError):
            replace(turn, status=TurnStatus.COMPLETED)
        with self.assertRaises(ConversationValidationError):
            replace(turn, status=TurnStatus.COMPLETED, assistant_message_id=turn.user_message_id)
        self.assertEqual(
            replace(turn, status=TurnStatus.COMPLETED, assistant_message_id=uuid4()).status,
            TurnStatus.COMPLETED,
        )

    def test_turn_timestamp_order(self) -> None:
        with self.assertRaises(ConversationValidationError):
            replace(pending(), updated_at=NOW - timedelta(seconds=1))

    def test_turn_rejects_invalid_content(self) -> None:
        for content in ("", " ", "\ud800"):
            with self.subTest(content=content):
                with self.assertRaises(ConversationValidationError):
                    TurnCommand(request_id=uuid4(), conversation_id=uuid4(), content=content)
                with self.assertRaises(ConversationValidationError):
                    GeneratedReply(content=content, actual_tokens=1)

    def test_turn_rejects_nil_identity(self) -> None:
        with self.assertRaises(ConversationValidationError):
            TurnCommand(request_id=UUID(int=0), conversation_id=uuid4(), content="hola")

    def test_generated_reply_metadata_only_in_repr(self) -> None:
        reply = GeneratedReply(content="confidential", actual_tokens=1)
        self.assertNotIn("confidential", repr(reply))
        with self.assertRaises(ConversationValidationError):
            GeneratedReply(content="hola", actual_tokens=-1)
