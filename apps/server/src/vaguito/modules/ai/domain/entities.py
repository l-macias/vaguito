from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from vaguito.modules.ai.domain.enums import ModelSource
from vaguito.modules.ai.domain.exceptions import (
    DomainValidationError,
)
from vaguito.modules.ai.domain.validation import (
    validate_aware_datetime,
    validate_json_settings,
    validate_priority,
    validate_text,
    validate_token_limit,
    validate_unique_strings,
)


def _empty_settings() -> dict[str, object]:
    return {}


@dataclass(frozen=True, slots=True, kw_only=True)
class Provider:
    slug: str
    display_name: str
    adapter: str

    id: UUID = field(default_factory=uuid4)
    credential_ref: str | None = None
    enabled: bool = False
    settings: dict[str, object] = field(
        default_factory=_empty_settings,
    )
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        validate_text(self.slug, "slug", 64)
        validate_text(self.display_name, "display_name", 128)
        validate_text(self.adapter, "adapter", 64)

        if self.credential_ref is not None:
            validate_text(
                self.credential_ref,
                "credential_ref",
                128,
            )

        validate_json_settings(self.settings)


@dataclass(frozen=True, slots=True, kw_only=True)
class Model:
    provider_id: UUID
    external_id: str
    display_name: str

    id: UUID = field(default_factory=uuid4)
    capabilities: tuple[str, ...] = ()
    enabled: bool = False
    available: bool = False
    source: ModelSource = ModelSource.MANUAL
    supported_operations: tuple[str, ...] = ()
    input_token_limit: int | None = None
    output_token_limit: int | None = None
    discovered_at: datetime | None = None
    last_seen_at: datetime | None = None
    last_verified_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        validate_text(
            self.external_id,
            "external_id",
            255,
        )
        validate_text(
            self.display_name,
            "display_name",
            255,
        )

        validate_unique_strings(
            self.capabilities,
            "capabilities",
            64,
        )

        validate_unique_strings(
            self.supported_operations,
            "supported_operations",
            128,
        )

        validate_token_limit(
            self.input_token_limit,
            "input_token_limit",
        )

        validate_token_limit(
            self.output_token_limit,
            "output_token_limit",
        )

        validate_aware_datetime(
            self.discovered_at,
            "discovered_at",
        )

        validate_aware_datetime(
            self.last_seen_at,
            "last_seen_at",
        )

        validate_aware_datetime(
            self.last_verified_at,
            "last_verified_at",
        )

        if (
            self.discovered_at is not None
            and self.last_seen_at is not None
            and self.last_seen_at < self.discovered_at
        ):
            raise DomainValidationError("Last seen cannot precede discovery.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Route:
    purpose: str
    model_id: UUID
    priority: int

    id: UUID = field(default_factory=uuid4)
    enabled: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        validate_text(self.purpose, "purpose", 64)
        validate_priority(self.priority)
