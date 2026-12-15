from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.entities import Model, Provider


class AuditAction(StrEnum):
    PROVIDER_REGISTERED = "provider_registered"
    PROVIDER_ENABLED = "provider_enabled"
    PROVIDER_DISABLED = "provider_disabled"
    MODEL_REGISTERED = "model_registered"
    MODEL_UPDATED = "model_updated"
    MODEL_ENABLED = "model_enabled"
    MODEL_DISABLED = "model_disabled"

    CAPABILITY_ATTESTED = "capability_attested"
    CAPABILITY_VERIFIED = "capability_verified"
    CAPABILITY_REVOKED = "capability_revoked"

    QUOTA_GROUP_CONFIGURED = "quota_group_configured"
    ECONOMIC_POLICY_CONFIGURED = "economic_policy_configured"
    QUOTA_GROUP_BLOCKED = "quota_group_blocked"

    RESERVATION_RECOVERED = "reservation_recovered"


@dataclass(frozen=True, slots=True, kw_only=True)
class AuditEvent:
    id: UUID
    provider_id: UUID
    model_id: UUID | None
    action: AuditAction
    revision: int
    details: dict[str, object]
    created_at: datetime


class CatalogAdministrationRepository(Protocol):
    async def register_provider(
        self,
        provider: Provider,
    ) -> Provider: ...

    async def set_provider_enabled(
        self,
        provider_slug: str,
        enabled: bool,
    ) -> Provider: ...

    async def register_model(
        self,
        provider_slug: str,
        external_id: str,
        display_name: str,
    ) -> Model: ...

    async def update_model_name(
        self,
        provider_slug: str,
        external_id: str,
        display_name: str,
    ) -> Model: ...

    async def set_model_enabled(
        self,
        provider_slug: str,
        external_id: str,
        enabled: bool,
    ) -> Model: ...

    async def list_audit_events(
        self,
        provider_slug: str,
        limit: int,
    ) -> list[AuditEvent]: ...
