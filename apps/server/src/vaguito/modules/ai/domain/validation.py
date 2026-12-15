import json

from vaguito.modules.ai.domain.exceptions import (
    DomainValidationError,
)


def validate_text(
    value: str,
    field_name: str,
    max_length: int,
) -> None:
    if not value.strip():
        raise DomainValidationError(f"{field_name} cannot be empty.")

    if value != value.strip():
        raise DomainValidationError(f"{field_name} cannot contain surrounding whitespace.")

    if len(value) > max_length:
        raise DomainValidationError(f"{field_name} exceeds {max_length} characters.")


def validate_priority(priority: int) -> None:
    if priority < 0:
        raise DomainValidationError("Priority cannot be negative.")


def validate_json_settings(
    settings: dict[str, object],
) -> None:
    try:
        json.dumps(settings, allow_nan=False)
    except (TypeError, ValueError, OverflowError) as exc:
        raise DomainValidationError("Provider settings must be JSON serializable.") from exc
