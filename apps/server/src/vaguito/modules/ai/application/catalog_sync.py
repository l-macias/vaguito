from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from vaguito.modules.ai.application.provider_registry import (
    ProviderRegistry,
)
from vaguito.modules.ai.domain.catalog import (
    CatalogSyncRepository,
    CatalogSyncResult,
)
from vaguito.modules.ai.domain.provider_errors import (
    ProviderResponseError,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


class CatalogSyncService:
    def __init__(
        self,
        repository: CatalogSyncRepository,
        registry: ProviderRegistry,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._repository = repository
        self._registry = registry
        self._clock = clock

    async def synchronize(
        self,
        provider_id: UUID,
    ) -> CatalogSyncResult:
        snapshot = await self._repository.get_snapshot(
            provider_id,
        )

        adapter = self._registry.get(
            snapshot.provider.adapter,
        )

        discovered = await adapter.discover_models(
            snapshot.provider,
        )

        if not discovered:
            raise ProviderResponseError("The provider returned an empty catalog.")

        identifiers = {model.external_id for model in discovered}

        if len(identifiers) != len(discovered):
            raise ProviderResponseError("The provider returned duplicate identifiers.")

        return await self._repository.synchronize(
            snapshot=snapshot,
            discovered=discovered,
            synchronized_at=self._clock(),
        )
