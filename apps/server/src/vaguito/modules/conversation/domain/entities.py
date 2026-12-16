from dataclasses import dataclass, field, replace
from datetime import datetime
from uuid import UUID, uuid4

from vaguito.modules.conversation.domain.enums import ConversationRole, ConversationStatus
from vaguito.modules.conversation.domain.exceptions import ConversationValidationError
from vaguito.modules.conversation.domain.validation import (
    normalize_datetime,
    require_instance,
    validate_content,
    validate_id,
    validate_integer,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ConversationMessage:
    conversation_id: UUID
    sequence: int
    role: ConversationRole
    content: str = field(repr=False)
    created_at: datetime
    id: UUID = field(default_factory=uuid4)
    execution_id: UUID | None = None

    def __post_init__(self) -> None:
        validate_id(self.id, "message id")
        validate_id(self.conversation_id, "conversation id")
        validate_integer(self.sequence, "sequence", minimum=1)
        require_instance(self.role, ConversationRole, "message role")
        validate_content(self.content, "message content")
        object.__setattr__(self, "created_at", normalize_datetime(self.created_at, "created_at"))
        if self.role == ConversationRole.ASSISTANT:
            validate_id(self.execution_id, "assistant execution id")
        elif self.execution_id is not None:
            raise ConversationValidationError("User messages cannot reference an execution.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Conversation:
    created_at: datetime
    updated_at: datetime
    id: UUID = field(default_factory=uuid4)
    system_instruction: str | None = field(default=None, repr=False)
    status: ConversationStatus = ConversationStatus.ACTIVE
    revision: int = 0
    message_count: int = 0

    def __post_init__(self) -> None:
        validate_id(self.id, "conversation id")
        require_instance(self.status, ConversationStatus, "conversation status")
        validate_integer(self.revision, "revision", minimum=0)
        validate_integer(self.message_count, "message count", minimum=0)
        if self.revision < self.message_count:
            raise ConversationValidationError("Revision cannot precede message count.")
        if self.system_instruction is not None:
            validate_content(self.system_instruction, "system instruction")
        object.__setattr__(self, "created_at", normalize_datetime(self.created_at, "created_at"))
        object.__setattr__(self, "updated_at", normalize_datetime(self.updated_at, "updated_at"))
        if self.updated_at < self.created_at:
            raise ConversationValidationError("Update cannot precede creation.")

    @classmethod
    def create(cls, *, now: datetime, system_instruction: str | None = None) -> "Conversation":
        return cls(created_at=now, updated_at=now, system_instruction=system_instruction)

    def _check_change(self, now: datetime) -> datetime:
        if self.status != ConversationStatus.ACTIVE:
            raise ConversationValidationError("Conversation is archived.")
        at = normalize_datetime(now, "now")
        if at < self.updated_at:
            raise ConversationValidationError("Conversation clock moved backwards.")
        return at

    def append(
        self,
        *,
        role: ConversationRole,
        content: str,
        now: datetime,
        execution_id: UUID | None = None,
    ) -> tuple["Conversation", ConversationMessage]:
        at = self._check_change(now)
        message = ConversationMessage(
            conversation_id=self.id,
            sequence=self.message_count + 1,
            role=role,
            content=content,
            created_at=at,
            execution_id=execution_id,
        )
        return replace(
            self,
            updated_at=at,
            revision=self.revision + 1,
            message_count=message.sequence,
        ), message

    def archive(self, *, now: datetime) -> "Conversation":
        at = self._check_change(now)
        return replace(
            self,
            status=ConversationStatus.ARCHIVED,
            updated_at=at,
            revision=self.revision + 1,
        )
