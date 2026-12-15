from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from vaguito.modules.ai.domain.administration import AuditAction
from vaguito.modules.ai.domain.enums import ModelSource


class CatalogOutput(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        frozen=True,
    )


class ProviderOutput(CatalogOutput):
    id: UUID
    slug: str
    display_name: str
    adapter: str
    enabled: bool


class ModelOutput(CatalogOutput):
    id: UUID
    external_id: str
    display_name: str
    source: ModelSource
    enabled: bool
    available: bool

    capabilities: tuple[str, ...]
    supported_operations: tuple[str, ...]

    input_token_limit: int | None
    output_token_limit: int | None

    discovered_at: datetime | None
    last_seen_at: datetime | None
    last_verified_at: datetime | None


class CatalogSyncOutput(CatalogOutput):
    provider_id: UUID
    revision: int
    discovered: int
    inserted: int
    updated: int
    unchanged: int
    unavailable: int
    reactivated: int
    manual_preserved: int
    synchronized_at: datetime


class AuditEventOutput(CatalogOutput):
    id: UUID
    provider_id: UUID
    model_id: UUID | None
    action: AuditAction
    revision: int
    details: dict[str, object]
    created_at: datetime
