from datetime import UTC, datetime
from uuid import UUID

from vaguito.modules.conversation.domain.exceptions import ConversationValidationError


def require_instance(value: object, expected: type[object], name: str) -> None:
    if not isinstance(value, expected):
        raise ConversationValidationError(f"Invalid {name}.")


def validate_id(value: object, name: str) -> None:
    if not isinstance(value, UUID) or value.int == 0:
        raise ConversationValidationError(f"{name} must be a non-nil UUID.")


def validate_integer(value: object, name: str, *, minimum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ConversationValidationError(f"{name} must be an integer of at least {minimum}.")


def validate_content(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ConversationValidationError(f"{name} must be nonempty text.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ConversationValidationError(f"{name} must be valid UTF-8 text.") from None


def normalize_datetime(value: datetime, name: str) -> datetime:
    require_instance(value, datetime, name)
    if value.tzinfo is None or value.utcoffset() is None:
        raise ConversationValidationError(f"{name} must be timezone-aware.")
    return value.astimezone(UTC)
