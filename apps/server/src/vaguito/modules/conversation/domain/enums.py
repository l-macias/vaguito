from enum import StrEnum


class ConversationStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class ConversationRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
