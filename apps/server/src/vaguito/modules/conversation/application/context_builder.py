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


class ContextBuilder:
    """Read only a bounded, revision-checked page; never invoke an AI provider."""

    def __init__(self, *, repository: ConversationRepository, limits: ContextLimits) -> None:
        require_instance(limits, ContextLimits, "context limits")
        self._repository = repository
        self._limits = limits

    async def build(self, conversation: Conversation) -> ContextWindow:
        require_instance(conversation, Conversation, "conversation")
        if conversation.status != ConversationStatus.ACTIVE or not conversation.message_count:
            raise ConversationValidationError("An active conversation with messages is required.")
        history = await self._repository.read_messages(
            conversation_id=conversation.id,
            before_sequence=None,
            limit=min(conversation.message_count, self._limits.max_messages),
            expected_revision=conversation.revision,
        )
        return select_context(conversation, history, limits=self._limits)
