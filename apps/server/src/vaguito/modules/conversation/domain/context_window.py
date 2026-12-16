from dataclasses import dataclass, field

from vaguito.modules.conversation.domain.entities import Conversation, ConversationMessage
from vaguito.modules.conversation.domain.enums import ConversationRole, ConversationStatus
from vaguito.modules.conversation.domain.exceptions import ConversationValidationError
from vaguito.modules.conversation.domain.validation import require_instance, validate_integer


@dataclass(frozen=True, slots=True, kw_only=True)
class ContextLimits:
    """Explicit content bounds, independent of provider token estimates."""

    max_messages: int
    max_message_bytes: int
    max_system_instruction_bytes: int
    max_total_content_bytes: int

    def __post_init__(self) -> None:
        for name, value in (
            ("max messages", self.max_messages),
            ("max message bytes", self.max_message_bytes),
            ("max system instruction bytes", self.max_system_instruction_bytes),
            ("max total content bytes", self.max_total_content_bytes),
        ):
            validate_integer(value, name, minimum=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class ContextWindow:
    conversation: Conversation = field(repr=False)
    messages: tuple[ConversationMessage, ...] = field(repr=False)

    user_prefix: str = field(default="", repr=False)

    @property
    def omitted_messages(self) -> int:
        return self.conversation.message_count - len(self.messages)

    @property
    def content_bytes(self) -> int:
        return (
            len(self.user_prefix.encode("utf-8"))
            + len((self.conversation.system_instruction or "").encode("utf-8"))
            + sum(len(message.content.encode("utf-8")) for message in self.messages)
        )


def select_context(
    conversation: Conversation,
    history: tuple[ConversationMessage, ...],
    *,
    limits: ContextLimits,
    user_prefix: str = "",
) -> ContextWindow:
    """Select a contiguous suffix of complete turns and the latest user message."""
    require_instance(conversation, Conversation, "conversation")
    require_instance(limits, ContextLimits, "context limits")
    require_instance(history, tuple, "history")
    if conversation.status != ConversationStatus.ACTIVE:
        raise ConversationValidationError("Conversation is archived.")
    if not history or len(history) != min(conversation.message_count, limits.max_messages):
        raise ConversationValidationError("Expected the complete bounded history tail.")

    first_sequence = conversation.message_count - len(history) + 1
    for sequence, message in enumerate(history, start=first_sequence):
        require_instance(message, ConversationMessage, "history message")
        if (
            message.conversation_id != conversation.id
            or message.sequence != sequence
            or not conversation.created_at <= message.created_at <= conversation.updated_at
        ):
            raise ConversationValidationError("History does not match conversation snapshot.")

    latest = history[-1]
    if latest.role != ConversationRole.USER:
        raise ConversationValidationError("Context must end with a user message.")
    system_bytes = len((conversation.system_instruction or "").encode("utf-8"))
    latest_bytes = len((user_prefix + latest.content).encode("utf-8"))
    total = system_bytes + latest_bytes
    if (
        system_bytes > limits.max_system_instruction_bytes
        or latest_bytes > limits.max_message_bytes
        or total > limits.max_total_content_bytes
    ):
        raise ConversationValidationError("Required context exceeds configured content limits.")

    start = len(history) - 1
    while start >= 2:
        user, assistant = history[start - 2], history[start - 1]
        if user.role != ConversationRole.USER or assistant.role != ConversationRole.ASSISTANT:
            break
        user_bytes = len(user.content.encode("utf-8"))
        assistant_bytes = len(assistant.content.encode("utf-8"))
        pair_bytes = user_bytes + assistant_bytes
        if (
            max(user_bytes, assistant_bytes) > limits.max_message_bytes
            or total + pair_bytes > limits.max_total_content_bytes
        ):
            break
        start -= 2
        total += pair_bytes

    return ContextWindow(
        conversation=conversation, messages=history[start:], user_prefix=user_prefix
    )
