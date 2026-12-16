from typing import Protocol
from uuid import UUID

from vaguito.modules.conversation.domain.entities import Conversation, ConversationMessage


class ConversationRepository(Protocol):
    """Persistence port; mutations must be atomic and revision-checked."""

    async def create(self, conversation: Conversation) -> None:
        """Insert a new empty conversation; reject duplicate identity."""
        ...

    async def get(self, conversation_id: UUID) -> Conversation:
        """Raise ConversationNotFoundError if the conversation does not exist."""
        ...

    async def append_message(
        self, *, previous: Conversation, updated: Conversation, message: ConversationMessage
    ) -> None:
        """Atomically compare revision, validate transition and insert the message.

        Reject duplicate message or execution identities and stale revisions.
        Never change existing messages.
        """
        ...

    async def archive(self, *, previous: Conversation, updated: Conversation) -> None:
        """Atomically compare revision and persist an archive transition."""
        ...

    async def read_messages(
        self,
        *,
        conversation_id: UUID,
        before_sequence: int | None,
        limit: int,
        expected_revision: int,
    ) -> tuple[ConversationMessage, ...]:
        """Read the latest bounded page in ascending sequence order.

        The cursor is exclusive; None starts at the newest message.
        Check the revision and read messages within one consistent snapshot.
        Reject stale revisions, unknown conversations and invalid bounds.
        """
        ...
