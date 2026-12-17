from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import UUID, uuid5

from vaguito.modules.conversation.application.context_builder import ContextBuilder
from vaguito.modules.conversation.domain.entities import Conversation
from vaguito.modules.conversation.domain.enums import ConversationRole
from vaguito.modules.conversation.domain.exceptions import ConversationConflictError
from vaguito.modules.conversation.domain.repositories import ConversationRepository
from vaguito.modules.conversation.domain.turns import (
    ConversationGenerator,
    GenerationRejectedError,
    Turn,
    TurnCommand,
    TurnRepository,
    TurnResult,
)
from vaguito.modules.household.domain.access import Operation


def utc_now() -> datetime:
    return datetime.now(UTC)


class ConversationService:
    """One durable claim, one routed execution, one atomic assistant append."""

    def __init__(
        self,
        *,
        conversations: ConversationRepository,
        turns: TurnRepository,
        context_builder: ContextBuilder,
        generator: ConversationGenerator,
        check_access: Callable[[Operation], Awaitable[None]] | None = None,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._conversations = conversations
        self._turns = turns
        self._context_builder = context_builder
        self._generator = generator
        self._clock = clock
        self._check_access = check_access

    async def create(self, *, system_instruction: str | None = None) -> Conversation:
        value = Conversation.create(now=self._clock(), system_instruction=system_instruction)
        await self._conversations.create(value)
        return value

    async def get_turn(self, turn_id: UUID) -> Turn:
        return await self._turns.get(turn_id)

    async def submit(self, command: TurnCommand) -> TurnResult:
        with self._turns.ownership(command.request_id):
            return await self._submit_owned(command)

    async def submit_isolated(
        self, *, request_id: UUID, content: str, system_instruction: str
    ) -> TurnResult:
        """Claim against the exact empty revision. Never reuse chat history or memories."""
        now = self._clock()
        previous = Conversation(
            id=uuid5(request_id, "vaguito-isolated-v1"),
            created_at=now,
            updated_at=now,
            system_instruction=system_instruction,
        )
        command = TurnCommand(request_id=request_id, conversation_id=previous.id, content=content)
        with self._turns.ownership(request_id):
            await self._conversations.create(previous)
            return await self._submit_owned(command, initial=previous)

    async def _submit_owned(
        self, command: TurnCommand, *, initial: Conversation | None = None
    ) -> TurnResult:
        previous = initial or await self._conversations.get(command.conversation_id)
        current, user = previous.append(
            role=ConversationRole.USER, content=command.content, now=self._clock()
        )
        turn = Turn(
            id=command.request_id,
            conversation_id=current.id,
            user_message_id=user.id,
            created_at=user.created_at,
            updated_at=user.created_at,
        )
        # Resolve exact versions before claiming. A stale selection writes nothing.
        prefix = await self._context_builder.resolve_prefix(command.memory_versions)
        await self._turns.begin(previous=previous, updated=current, user=user, turn=turn)

        # No external call can have happened at this point.
        try:
            context = await self._context_builder.build(current, user_prefix=prefix)
            if context.messages[-1] != user:
                raise ConversationConflictError("Context does not end in the claimed message.")
            if self._check_access is not None:
                await self._check_access(Operation.READ)
        except Exception:
            await self._turns.fail(turn=turn, now=self._clock())
            raise

        # Only a proven rejection can release the claim. Unknown failures,
        # cancellation or persistence failures leave the turn pending.
        try:
            reply = await self._generator.generate(turn_id=turn.id, context=context)
        except GenerationRejectedError:
            await self._turns.fail(turn=turn, now=self._clock())
            raise

        updated, assistant = current.append(
            role=ConversationRole.ASSISTANT,
            content=reply.content,
            now=self._clock(),
            execution_id=turn.id,
        )
        completed = await self._turns.complete(
            previous=current,
            updated=updated,
            assistant=assistant,
            turn=turn,
            actual_tokens=reply.actual_tokens,
        )
        if self._check_access is not None:
            await self._check_access(Operation.OUTPUT)
        return TurnResult(
            turn=completed, assistant=assistant, omitted_messages=context.omitted_messages
        )
