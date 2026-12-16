class ConversationError(Exception):
    """Base conversation domain error."""


class ConversationValidationError(ConversationError):
    """Invalid conversation state or input."""


class ConversationNotFoundError(ConversationError):
    """Conversation does not exist."""


class ConversationConflictError(ConversationError):
    """Duplicate identity or stale revision."""
