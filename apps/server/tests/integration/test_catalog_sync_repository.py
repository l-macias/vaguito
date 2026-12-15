from collections.abc import AsyncGenerator
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.catalog import (
    CatalogConflictError,
)
from vaguito.modules.ai.domain.discovery import DiscoveredModel
from vaguito.modules.ai.domain.entities import (
    Model,
    Provider,
    Route,
)
from vaguito.modules.ai.domain.enums import ModelSource
from vaguito.modules.ai.domain.provider_errors import (
    ProviderResponseError,
)
from vaguito.modules.ai.infrastructure.repositories.catalog import (
    SQLAlchemyCatalogSyncRepository,
)
from vaguito.modules.ai.infrastructure.unit_of_work import (
    catalog_unit_of_work,
)

FIRST_SYNC = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)

SECOND_SYNC = FIRST_SYNC + timedelta(hours=1)


@pytest.fixture
async def database(
    migrated_database: None,
) -> AsyncGenerator[Database, None]:
    instance = Database(
        get_settings().database_url,
    )

    try:
        yield instance
    finally:
        await instance.close()


@pytest.fixture
async def provider(
    database: Database,
) -> Provider:
    async with catalog_unit_of_work(database) as uow:
        created = await uow.providers.add(
            Provider(
                slug="test",
                display_name="Test",
                adapter="test",
            )
        )

        await uow.commit()

    return created


def discovered_model(
    external_id: str = "first",
    display_name: str = "First Model",
) -> DiscoveredModel:
    return DiscoveredModel(
        external_id=external_id,
        display_name=display_name,
        capabilities=("text",),
        supported_operations=("generateContent",),
        input_token_limit=10000,
        output_token_limit=2000,
    )


async def test_new_models_are_persisted(
    database: Database,
    provider: Provider,
) -> None:
    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    snapshot = await repository.get_snapshot(
        provider.id,
    )

    result = await repository.synchronize(
        snapshot,
        (discovered_model(),),
        FIRST_SYNC,
    )

    assert result.inserted == 1
    assert result.revision == 1

    async with catalog_unit_of_work(database) as uow:
        models = await uow.models.list_by_provider(
            provider.id,
        )

        assert len(models) == 1

        model = models[0]

        assert model.source == ModelSource.DISCOVERED
        assert model.available is True
        assert model.enabled is False
        assert model.input_token_limit == 10000
        assert model.output_token_limit == 2000
        assert model.discovered_at == FIRST_SYNC
        assert model.last_seen_at == FIRST_SYNC
        assert model.last_verified_at is None


async def test_repeated_sync_is_idempotent(
    database: Database,
    provider: Provider,
) -> None:
    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    await repository.synchronize(
        await repository.get_snapshot(provider.id),
        (discovered_model(),),
        FIRST_SYNC,
    )

    async with catalog_unit_of_work(database) as uow:
        before = await uow.models.list_by_provider(
            provider.id,
        )

    result = await repository.synchronize(
        await repository.get_snapshot(provider.id),
        (discovered_model(),),
        SECOND_SYNC,
    )

    assert result.inserted == 0
    assert result.updated == 0
    assert result.unchanged == 1
    assert result.revision == 2

    async with catalog_unit_of_work(database) as uow:
        after = await uow.models.list_by_provider(
            provider.id,
        )

        assert len(after) == 1
        assert after[0].id == before[0].id
        assert after[0].discovered_at == FIRST_SYNC
        assert after[0].last_seen_at == SECOND_SYNC


async def test_sync_preserves_authorization_and_routes(
    database: Database,
    provider: Provider,
) -> None:
    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    await repository.synchronize(
        await repository.get_snapshot(provider.id),
        (discovered_model(),),
        FIRST_SYNC,
    )

    async with catalog_unit_of_work(database) as uow:
        models = await uow.models.list_by_provider(
            provider.id,
        )

        model = await uow.models.update(
            replace(
                models[0],
                enabled=True,
                capabilities=("text", "vision"),
                last_verified_at=FIRST_SYNC,
            )
        )

        route = await uow.routes.add(
            Route(
                purpose="conversation",
                model_id=model.id,
                priority=0,
                enabled=True,
            )
        )

        await uow.commit()

    result = await repository.synchronize(
        await repository.get_snapshot(provider.id),
        (
            discovered_model(
                display_name="Updated Model",
            ),
        ),
        SECOND_SYNC,
    )

    assert result.updated == 1

    async with catalog_unit_of_work(database) as uow:
        stored = await uow.models.get(model.id)

        assert stored is not None
        assert stored.enabled is True
        assert stored.display_name == "Updated Model"
        assert "vision" in stored.capabilities
        assert stored.last_verified_at == FIRST_SYNC

        assert await uow.routes.get(route.id) == route


async def test_missing_models_become_unavailable(
    database: Database,
    provider: Provider,
) -> None:
    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    await repository.synchronize(
        await repository.get_snapshot(provider.id),
        (
            discovered_model("first"),
            discovered_model("second"),
        ),
        FIRST_SYNC,
    )

    result = await repository.synchronize(
        await repository.get_snapshot(provider.id),
        (discovered_model("first"),),
        SECOND_SYNC,
    )

    assert result.unavailable == 1

    async with catalog_unit_of_work(database) as uow:
        model = await uow.models.get_by_external_id(
            provider.id,
            "second",
        )

        assert model is not None
        assert model.available is False
        assert model.last_seen_at == FIRST_SYNC


async def test_reappearing_models_are_restored(
    database: Database,
    provider: Provider,
) -> None:
    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    await repository.synchronize(
        await repository.get_snapshot(provider.id),
        (
            discovered_model("first"),
            discovered_model("second"),
        ),
        FIRST_SYNC,
    )

    await repository.synchronize(
        await repository.get_snapshot(provider.id),
        (discovered_model("first"),),
        SECOND_SYNC,
    )

    result = await repository.synchronize(
        await repository.get_snapshot(provider.id),
        (
            discovered_model("first"),
            discovered_model("second"),
        ),
        SECOND_SYNC + timedelta(hours=1),
    )

    assert result.reactivated == 1
    assert result.inserted == 0


async def test_manual_models_are_preserved(
    database: Database,
    provider: Provider,
) -> None:
    async with catalog_unit_of_work(database) as uow:
        manual = await uow.models.add(
            Model(
                provider_id=provider.id,
                external_id="manual-model",
                display_name="Manual Model",
                available=True,
                enabled=True,
                source=ModelSource.MANUAL,
            )
        )

        await uow.commit()

    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    result = await repository.synchronize(
        await repository.get_snapshot(provider.id),
        (discovered_model(),),
        FIRST_SYNC,
    )

    assert result.manual_preserved == 1

    async with catalog_unit_of_work(database) as uow:
        assert await uow.models.get(manual.id) == manual


async def test_stale_revision_is_rejected(
    database: Database,
    provider: Provider,
) -> None:
    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    first = await repository.get_snapshot(provider.id)
    second = await repository.get_snapshot(provider.id)

    await repository.synchronize(
        second,
        (discovered_model("newer"),),
        SECOND_SYNC,
    )

    with pytest.raises(CatalogConflictError):
        await repository.synchronize(
            first,
            (discovered_model("older"),),
            FIRST_SYNC,
        )

    async with catalog_unit_of_work(database) as uow:
        models = await uow.models.list_by_provider(
            provider.id,
        )

        assert len(models) == 1
        assert models[0].external_id == "newer"


async def test_provider_change_invalidates_snapshot(
    database: Database,
    provider: Provider,
) -> None:
    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    snapshot = await repository.get_snapshot(
        provider.id,
    )

    async with catalog_unit_of_work(database) as uow:
        await uow.providers.update(
            replace(
                provider,
                credential_ref="VAGUITO_SECRET_OTHER",
            )
        )

        await uow.commit()

    with pytest.raises(CatalogConflictError):
        await repository.synchronize(
            snapshot,
            (discovered_model(),),
            FIRST_SYNC,
        )

    current = await repository.get_snapshot(provider.id)

    assert current.revision == snapshot.revision


async def test_empty_catalog_does_not_change_revision(
    database: Database,
    provider: Provider,
) -> None:
    repository = SQLAlchemyCatalogSyncRepository(
        database,
    )

    snapshot = await repository.get_snapshot(
        provider.id,
    )

    with pytest.raises(ProviderResponseError):
        await repository.synchronize(
            snapshot,
            (),
            FIRST_SYNC,
        )

    current = await repository.get_snapshot(provider.id)

    assert current.revision == snapshot.revision
