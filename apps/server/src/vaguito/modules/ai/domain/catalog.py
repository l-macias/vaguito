from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.discovery import DiscoveredModel
from vaguito.modules.ai.domain.entities import Provider
from vaguito.modules.ai.domain.exceptions import AIDomainError


class CatalogConflictError(AIDomainError):
    """The catalog changed during synchronization."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogSnapshot:
    provider: Provider
    revision: int


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogSyncResult:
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


class CatalogSyncRepository(Protocol):
    async def get_snapshot(
        self,
        provider_id: UUID,
    ) -> CatalogSnapshot: ...

    async def synchronize(
        self,
        snapshot: CatalogSnapshot,
        discovered: tuple[DiscoveredModel, ...],
        synchronized_at: datetime,
    ) -> CatalogSyncResult: ...
