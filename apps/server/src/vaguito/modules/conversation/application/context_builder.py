from typing import Protocol
from uuid import UUID

from vaguito.modules.conversation.domain.context_window import (
    ContextLimits,
    ContextWindow,
    select_context,
)
from vaguito.modules.conversation.domain.entities import Conversation
from vaguito.modules.conversation.domain.enums import ConversationStatus
from vaguito.modules.conversation.domain.exceptions import ConversationValidationError
from vaguito.modules.conversation.domain.repositories import ConversationRepository
from vaguito.modules.conversation.domain.validation import require_instance


class MemorySource(Protocol):
    async def prefix(self, versions: tuple[UUID, ...]) -> str: ...


class ContextBuilder:
    """Read only a bounded, revision-checked page; never invoke an AI provider."""

    def __init__(
        self,
        *,
        repository: ConversationRepository,
        limits: ContextLimits,
        memory: MemorySource | None = None,
    ) -> None:
        require_instance(limits, ContextLimits, "context limits")
        self._repository = repository
        self._limits = limits
        self._memory = memory

    async def resolve_prefix(self, versions: tuple[UUID, ...]) -> str:
        if not versions:
            return ""
        if self._memory is None:
            raise ConversationValidationError("Memory is unavailable.")
        return await self._memory.prefix(versions)

    async def build(self, conversation: Conversation, *, user_prefix: str = "") -> ContextWindow:
        require_instance(conversation, Conversation, "conversation")
        if conversation.status != ConversationStatus.ACTIVE or not conversation.message_count:
            raise ConversationValidationError("An active conversation with messages is required.")
        history = await self._repository.read_messages(
            conversation_id=conversation.id,
            before_sequence=None,
            limit=min(conversation.message_count, self._limits.max_messages),
            expected_revision=conversation.revision,
        )
        return select_context(conversation, history, limits=self._limits, user_prefix=user_prefix)
