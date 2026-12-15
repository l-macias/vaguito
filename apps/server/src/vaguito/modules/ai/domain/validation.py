import json
from datetime import datetime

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


def validate_token_limit(
    value: int | None,
    field_name: str,
) -> None:
    if value is not None and value <= 0:
        raise DomainValidationError(f"{field_name} must be positive.")


def validate_unique_strings(
    values: tuple[str, ...],
    field_name: str,
    max_length: int,
) -> None:
    for value in values:
        validate_text(value, field_name, max_length)

    if len(set(values)) != len(values):
        raise DomainValidationError(f"{field_name} cannot contain duplicates.")


def validate_aware_datetime(
    value: datetime | None,
    field_name: str,
) -> None:
    if value is None:
        return

    if value.tzinfo is None or value.utcoffset() is None:
        raise DomainValidationError(f"{field_name} must include timezone information.")
