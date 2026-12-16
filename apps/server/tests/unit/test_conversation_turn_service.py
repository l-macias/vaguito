import asyncio
import unittest
from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from vaguito.modules.conversation.application.context_builder import ContextBuilder
from vaguito.modules.conversation.application.turn_service import ConversationService
from vaguito.modules.conversation.domain.context_window import ContextLimits, ContextWindow
from vaguito.modules.conversation.domain.entities import Conversation, ConversationMessage
from vaguito.modules.conversation.domain.exceptions import (
    ConversationConflictError,
    ConversationValidationError,
)
from vaguito.modules.conversation.domain.turns import (
    GeneratedReply,
    GenerationRejectedError,
    Turn,
    TurnCommand,
    TurnStatus,
)

NOW = datetime(2026, 12, 16, tzinfo=UTC)


class MemoryConversations:
    def __init__(self) -> None:
        self.current = Conversation.create(now=NOW)
        self.messages: list[ConversationMessage] = []

    async def create(self, conversation: Conversation) -> None:
        self.current = conversation

    async def get(self, conversation_id: UUID) -> Conversation:
        assert conversation_id == self.current.id
        return self.current

    async def append_message(
        self,
        *,
        previous: Conversation,
        updated: Conversation,
        message: ConversationMessage,
    ) -> None:
        assert previous == self.current
        self.current = updated
        self.messages.append(message)

    async def archive(self, *, previous: Conversation, updated: Conversation) -> None:
        assert previous == self.current
        self.current = updated

    async def read_messages(
        self,
        *,
        conversation_id: UUID,
        before_sequence: int | None,
        limit: int,
        expected_revision: int,
    ) -> tuple[ConversationMessage, ...]:
        assert conversation_id == self.current.id
        assert expected_revision == self.current.revision
        assert before_sequence is None
        return tuple(self.messages[-limit:])


class MemoryTurns:
    def ownership(self, turn_id: UUID) -> nullcontext[None]:
        return nullcontext()

    def __init__(self, conversations: MemoryConversations) -> None:
        self.conversations = conversations
        self.items: dict[UUID, Turn] = {}

    async def begin(
        self,
        *,
        previous: Conversation,
        updated: Conversation,
        user: ConversationMessage,
        turn: Turn,
    ) -> None:
        if turn.id in self.items:
            raise ConversationConflictError("Duplicate")
        self.items[turn.id] = turn
        await self.conversations.append_message(previous=previous, updated=updated, message=user)

    async def complete(
        self,
        *,
        previous: Conversation,
        updated: Conversation,
        assistant: ConversationMessage,
        turn: Turn,
        actual_tokens: int,
    ) -> Turn:
        assert actual_tokens == 5
        assert assistant.execution_id == turn.id
        await self.conversations.append_message(
            previous=previous, updated=updated, message=assistant
        )
        result = replace(
            turn,
            assistant_message_id=assistant.id,
            status=TurnStatus.COMPLETED,
        )
        self.items[turn.id] = result
        return result

    async def fail(self, *, turn: Turn, now: datetime) -> Turn:
        result = replace(turn, status=TurnStatus.FAILED, updated_at=now)
        self.items[turn.id] = result
        return result

    async def get(self, turn_id: UUID) -> Turn:
        return self.items[turn_id]


class SpyGenerator:
    def __init__(self, turns: MemoryTurns) -> None:
        self.turns = turns
        self.contexts: list[ContextWindow] = []
        self.error: BaseException | None = None

    async def generate(self, *, turn_id: UUID, context: ContextWindow) -> GeneratedReply:
        assert (await self.turns.get(turn_id)).status == TurnStatus.PENDING
        self.contexts.append(context)
        if self.error is not None:
            raise self.error
        return GeneratedReply(content="respuesta", actual_tokens=5)


class TestConversationTurnService(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.conversations = MemoryConversations()
        self.turns = MemoryTurns(self.conversations)
        self.generator = SpyGenerator(self.turns)
        self.service = ConversationService(
            conversations=self.conversations,
            turns=self.turns,
            generator=self.generator,
            clock=lambda: NOW,
            context_builder=ContextBuilder(
                repository=self.conversations,
                limits=ContextLimits(
                    max_messages=3,
                    max_message_bytes=32,
                    max_system_instruction_bytes=32,
                    max_total_content_bytes=128,
                ),
            ),
        )

    async def command(self, content: str = "hola") -> TurnCommand:
        conversation = await self.service.create(system_instruction="sistema")
        return TurnCommand(request_id=uuid4(), conversation_id=conversation.id, content=content)

    async def test_success_and_bounded_history(self) -> None:
        command = await self.command()
        result = await self.service.submit(command)
        self.assertEqual(result.turn.status, TurnStatus.COMPLETED)
        self.assertEqual(result.assistant.execution_id, command.request_id)
        for content in ("segundo", "tercero"):
            result = await self.service.submit(
                TurnCommand(
                    request_id=uuid4(),
                    conversation_id=command.conversation_id,
                    content=content,
                )
            )
        self.assertEqual(result.omitted_messages, 2)
        self.assertEqual(
            [message.content for message in self.generator.contexts[-1].messages],
            ["segundo", "respuesta", "tercero"],
        )
        self.assertEqual(self.conversations.current.message_count, 6)

    async def test_duplicate_never_invokes_generator_twice(self) -> None:
        command = await self.command()
        await self.service.submit(command)
        with self.assertRaises(ConversationConflictError):
            await self.service.submit(command)
        self.assertEqual(len(self.generator.contexts), 1)

    async def test_definitive_rejection_releases_claim(self) -> None:
        command = await self.command()
        self.generator.error = GenerationRejectedError("no eligible route")
        with self.assertRaises(GenerationRejectedError):
            await self.service.submit(command)
        self.assertEqual(
            (await self.service.get_turn(command.request_id)).status, TurnStatus.FAILED
        )
        self.assertEqual(len(self.conversations.messages), 1)

    async def test_context_limit_prevents_execution(self) -> None:
        command = await self.command("a" * 33)
        with self.assertRaises(ConversationValidationError):
            await self.service.submit(command)
        self.assertEqual(
            (await self.service.get_turn(command.request_id)).status, TurnStatus.FAILED
        )
        self.assertEqual(len(self.generator.contexts), 0)

    async def test_uncertain_failure_preserves_pending_turn(self) -> None:
        command = await self.command()
        self.generator.error = RuntimeError("unknown")
        with self.assertRaises(RuntimeError):
            await self.service.submit(command)
        self.assertEqual(
            (await self.service.get_turn(command.request_id)).status, TurnStatus.PENDING
        )
        self.assertEqual(len(self.conversations.messages), 1)

    async def test_cancellation_preserves_pending_turn(self) -> None:
        command = await self.command()
        self.generator.error = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await self.service.submit(command)
        self.assertEqual(
            (await self.service.get_turn(command.request_id)).status, TurnStatus.PENDING
        )
