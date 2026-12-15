from collections.abc import AsyncGenerator
from functools import partial

import pytest
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.catalog_admin import (
    CatalogAdminService,
)
from vaguito.modules.ai.application.catalog_sync import (
    CatalogSyncService,
)
from vaguito.modules.ai.application.provider_registry import (
    ProviderRegistry,
)
from vaguito.modules.ai.domain.discovery import DiscoveredModel
from vaguito.modules.ai.domain.entities import Provider
from vaguito.modules.ai.domain.exceptions import (
    CatalogIntegrityError,
    CatalogNotFoundError,
)
from vaguito.modules.ai.domain.provider_errors import (
    ProviderNotRegisteredError,
)
from vaguito.modules.ai.infrastructure.repositories.administration import (
    SQLAlchemyCatalogAdministrationRepository,
)
from vaguito.modules.ai.infrastructure.repositories.catalog import (
    SQLAlchemyCatalogSyncRepository,
)
from vaguito.modules.ai.infrastructure.unit_of_work import (
    catalog_unit_of_work,
)


class FakeDiscoveryAdapter:
    @property
    def adapter(self) -> str:
        return "test"

    async def discover_models(
        self,
        provider: Provider,
    ) -> tuple[DiscoveredModel, ...]:
        return (
            DiscoveredModel(
                external_id="example-model",
                display_name="Example Model",
                supported_operations=("generateContent",),
                input_token_limit=10000,
                output_token_limit=1000,
            ),
        )


@pytest.fixture
async def admin(
    migrated_database: None,
) -> AsyncGenerator[CatalogAdminService, None]:
    database = Database(get_settings().database_url)

    registry = ProviderRegistry()
    registry.register(FakeDiscoveryAdapter())

    service = CatalogAdminService(
        unit_of_work_factory=partial(
            catalog_unit_of_work,
            database,
        ),
        registry=registry,
        synchronizer=CatalogSyncService(
            repository=SQLAlchemyCatalogSyncRepository(
                database,
            ),
            registry=registry,
        ),
        administration=SQLAlchemyCatalogAdministrationRepository(
            database,
        ),
    )

    try:
        yield service
    finally:
        await database.close()


async def register_example(
    admin: CatalogAdminService,
) -> Provider:
    return await admin.register_provider(
        slug="test-provider",
        display_name="Test Provider",
        adapter="test",
        credential_ref="VAGUITO_SECRET_TEST",
    )


async def test_provider_registration(
    admin: CatalogAdminService,
) -> None:
    provider = await register_example(admin)

    assert provider.enabled is False

    providers = await admin.list_providers()

    assert providers == [provider]


async def test_duplicate_provider_registration(
    admin: CatalogAdminService,
) -> None:
    await register_example(admin)

    with pytest.raises(CatalogIntegrityError):
        await register_example(admin)

    assert len(await admin.list_providers()) == 1


async def test_unregistered_adapter_is_rejected(
    admin: CatalogAdminService,
) -> None:
    with pytest.raises(ProviderNotRegisteredError):
        await admin.register_provider(
            slug="invalid-provider",
            display_name="Invalid Provider",
            adapter="unknown",
            credential_ref="VAGUITO_SECRET_TEST",
        )

    assert await admin.list_providers() == []


async def test_sync_unknown_provider(
    admin: CatalogAdminService,
) -> None:
    with pytest.raises(CatalogNotFoundError):
        await admin.synchronize("missing")


async def test_list_models_unknown_provider(
    admin: CatalogAdminService,
) -> None:
    with pytest.raises(CatalogNotFoundError):
        await admin.list_models("missing")


async def test_complete_administrative_workflow(
    admin: CatalogAdminService,
) -> None:
    provider = await register_example(admin)

    assert await admin.list_models(provider.slug) == []

    result = await admin.synchronize(provider.slug)

    assert result.inserted == 1
    assert result.revision == 1

    models = await admin.list_models(provider.slug)

    assert len(models) == 1
    assert models[0].external_id == "example-model"
    assert models[0].enabled is False
    assert models[0].available is True
    assert models[0].input_token_limit == 10000

    second = await admin.synchronize(provider.slug)

    assert second.inserted == 0
    assert second.unchanged == 1
    assert second.revision == 2

    providers = await admin.list_providers()

    assert providers[0].enabled is False
