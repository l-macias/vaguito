from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from vaguito.modules.conversation.domain.context_window import ContextWindow
from vaguito.modules.conversation.domain.entities import Conversation, ConversationMessage
from vaguito.modules.conversation.domain.exceptions import (
    ConversationError,
    ConversationValidationError,
)
from vaguito.modules.conversation.domain.validation import (
    normalize_datetime,
    require_instance,
    validate_content,
    validate_id,
    validate_integer,
)


class TurnStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class GenerationRejectedError(ConversationError):
    """Generation was definitively rejected without dispatch."""


class TurnNotFoundError(ConversationError):
    """Turn does not exist."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnCommand:
    request_id: UUID
    conversation_id: UUID
    content: str = field(repr=False)
    memory_versions: tuple[UUID, ...] = field(default=(), repr=False)

    def __post_init__(self) -> None:
        validate_id(self.request_id, "request id")
        validate_id(self.conversation_id, "conversation id")
        validate_content(self.content, "user content")
        require_instance(self.memory_versions, tuple, "memory selection")
        for version in self.memory_versions:
            validate_id(version, "memory version")


@dataclass(frozen=True, slots=True, kw_only=True)
class Turn:
    id: UUID
    conversation_id: UUID
    user_message_id: UUID
    created_at: datetime
    updated_at: datetime
    status: TurnStatus = TurnStatus.PENDING
    assistant_message_id: UUID | None = None

    def __post_init__(self) -> None:
        validate_id(self.id, "turn id")
        validate_id(self.conversation_id, "conversation id")
        validate_id(self.user_message_id, "user message id")
        require_instance(self.status, TurnStatus, "turn status")
        object.__setattr__(self, "created_at", normalize_datetime(self.created_at, "created_at"))
        object.__setattr__(self, "updated_at", normalize_datetime(self.updated_at, "updated_at"))
        if self.updated_at < self.created_at:
            raise ConversationValidationError("Turn update precedes creation.")
        if self.status == TurnStatus.COMPLETED:
            validate_id(self.assistant_message_id, "assistant message id")
            if self.assistant_message_id == self.user_message_id:
                raise ConversationValidationError("Turn messages must be distinct.")
        elif self.assistant_message_id is not None:
            raise ConversationValidationError("Only completed turns have an assistant message.")


@dataclass(frozen=True, slots=True, kw_only=True)
class GeneratedReply:
    content: str = field(repr=False)
    actual_tokens: int

    def __post_init__(self) -> None:
        validate_content(self.content, "assistant content")
        validate_integer(self.actual_tokens, "actual tokens", minimum=0)


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnResult:
    turn: Turn
    assistant: ConversationMessage = field(repr=False)
    omitted_messages: int


class ConversationGenerator(Protocol):
    async def generate(self, *, turn_id: UUID, context: ContextWindow) -> GeneratedReply: ...


class TurnRepository(Protocol):
    def ownership(self, turn_id: UUID) -> AbstractContextManager[None]: ...

    async def begin(
        self,
        *,
        previous: Conversation,
        updated: Conversation,
        user: ConversationMessage,
        turn: Turn,
    ) -> None: ...

    async def complete(
        self,
        *,
        previous: Conversation,
        updated: Conversation,
        assistant: ConversationMessage,
        turn: Turn,
        actual_tokens: int,
    ) -> Turn: ...

    async def fail(self, *, turn: Turn, now: datetime) -> Turn: ...

    async def get(self, turn_id: UUID) -> Turn: ...
