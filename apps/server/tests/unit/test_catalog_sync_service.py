from datetime import UTC, datetime
from uuid import UUID

import pytest
from vaguito.modules.ai.application.catalog_sync import (
    CatalogSyncService,
)
from vaguito.modules.ai.application.provider_registry import (
    ProviderRegistry,
)
from vaguito.modules.ai.domain.catalog import (
    CatalogSnapshot,
    CatalogSyncResult,
)
from vaguito.modules.ai.domain.discovery import DiscoveredModel
from vaguito.modules.ai.domain.entities import Provider
from vaguito.modules.ai.domain.provider_errors import (
    ProviderNotRegisteredError,
    ProviderResponseError,
    ProviderUnavailableError,
)

FIXED_TIME = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


class FakeCatalogRepository:
    def __init__(self) -> None:
        self.provider = Provider(
            slug="test",
            display_name="Test",
            adapter="test",
        )

        self.writes = 0

    async def get_snapshot(
        self,
        provider_id: UUID,
    ) -> CatalogSnapshot:
        assert provider_id == self.provider.id

        return CatalogSnapshot(
            provider=self.provider,
            revision=0,
        )

    async def synchronize(
        self,
        snapshot: CatalogSnapshot,
        discovered: tuple[DiscoveredModel, ...],
        synchronized_at: datetime,
    ) -> CatalogSyncResult:
        self.writes += 1

        return CatalogSyncResult(
            provider_id=snapshot.provider.id,
            revision=1,
            discovered=len(discovered),
            inserted=len(discovered),
            updated=0,
            unchanged=0,
            unavailable=0,
            reactivated=0,
            manual_preserved=0,
            synchronized_at=synchronized_at,
        )


class FakeDiscoveryAdapter:
    def __init__(
        self,
        models: tuple[DiscoveredModel, ...],
        fail: bool = False,
    ) -> None:
        self._models = models
        self._fail = fail

    @property
    def adapter(self) -> str:
        return "test"

    async def discover_models(
        self,
        provider: Provider,
    ) -> tuple[DiscoveredModel, ...]:
        if self._fail:
            raise ProviderUnavailableError("Simulated provider failure.")

        return self._models


def example_model() -> DiscoveredModel:
    return DiscoveredModel(
        external_id="test-model",
        display_name="Test Model",
    )


def fixed_clock() -> datetime:
    return FIXED_TIME


async def test_successful_synchronization() -> None:
    repository = FakeCatalogRepository()
    registry = ProviderRegistry()

    registry.register(
        FakeDiscoveryAdapter((example_model(),)),
    )

    service = CatalogSyncService(
        repository,
        registry,
        clock=fixed_clock,
    )

    result = await service.synchronize(
        repository.provider.id,
    )

    assert result.inserted == 1
    assert result.synchronized_at == FIXED_TIME
    assert repository.writes == 1


async def test_provider_failure_prevents_writes() -> None:
    repository = FakeCatalogRepository()
    registry = ProviderRegistry()

    registry.register(
        FakeDiscoveryAdapter((), fail=True),
    )

    service = CatalogSyncService(
        repository,
        registry,
    )

    with pytest.raises(ProviderUnavailableError):
        await service.synchronize(
            repository.provider.id,
        )

    assert repository.writes == 0


async def test_empty_catalog_prevents_writes() -> None:
    repository = FakeCatalogRepository()
    registry = ProviderRegistry()

    registry.register(
        FakeDiscoveryAdapter(()),
    )

    service = CatalogSyncService(
        repository,
        registry,
    )

    with pytest.raises(ProviderResponseError):
        await service.synchronize(
            repository.provider.id,
        )

    assert repository.writes == 0


async def test_duplicate_models_prevent_writes() -> None:
    repository = FakeCatalogRepository()
    registry = ProviderRegistry()

    registry.register(
        FakeDiscoveryAdapter(
            (example_model(), example_model()),
        )
    )

    service = CatalogSyncService(
        repository,
        registry,
    )

    with pytest.raises(ProviderResponseError):
        await service.synchronize(
            repository.provider.id,
        )

    assert repository.writes == 0


async def test_unregistered_adapter_prevents_writes() -> None:
    repository = FakeCatalogRepository()
    registry = ProviderRegistry()

    service = CatalogSyncService(
        repository,
        registry,
    )

    with pytest.raises(ProviderNotRegisteredError):
        await service.synchronize(
            repository.provider.id,
        )

    assert repository.writes == 0
