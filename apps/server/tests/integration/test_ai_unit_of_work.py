from collections.abc import AsyncGenerator
from uuid import uuid4

import pytest
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.entities import (
    Model,
    Provider,
    Route,
)
from vaguito.modules.ai.domain.exceptions import (
    CatalogIntegrityError,
)
from vaguito.modules.ai.infrastructure.unit_of_work import (
    catalog_unit_of_work,
)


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


def new_provider() -> Provider:
    return Provider(
        slug="test",
        display_name="Test Provider",
        adapter="test",
    )


async def test_commit_persists_entire_catalog(
    database: Database,
) -> None:
    async with catalog_unit_of_work(database) as uow:
        provider = await uow.providers.add(
            new_provider(),
        )

        model = await uow.models.add(
            Model(
                provider_id=provider.id,
                external_id="test-model",
                display_name="Test Model",
            )
        )

        route = await uow.routes.add(
            Route(
                purpose="conversation",
                model_id=model.id,
                priority=0,
            )
        )

        await uow.commit()

    async with catalog_unit_of_work(database) as uow:
        assert (
            await uow.providers.get(
                provider.id,
            )
            == provider
        )

        assert (
            await uow.models.get(
                model.id,
            )
            == model
        )

        assert (
            await uow.routes.get(
                route.id,
            )
            == route
        )


async def test_uncommitted_changes_are_rolled_back(
    database: Database,
) -> None:
    async with catalog_unit_of_work(database) as uow:
        provider = await uow.providers.add(
            new_provider(),
        )

    async with catalog_unit_of_work(database) as uow:
        assert (
            await uow.providers.get(
                provider.id,
            )
            is None
        )


async def test_explicit_rollback(
    database: Database,
) -> None:
    async with catalog_unit_of_work(database) as uow:
        provider = await uow.providers.add(
            new_provider(),
        )

        await uow.rollback()

    async with catalog_unit_of_work(database) as uow:
        assert (
            await uow.providers.get(
                provider.id,
            )
            is None
        )


async def test_integrity_error_rolls_back_transaction(
    database: Database,
) -> None:
    with pytest.raises(CatalogIntegrityError):
        async with catalog_unit_of_work(database) as uow:
            await uow.providers.add(
                new_provider(),
            )

            await uow.models.add(
                Model(
                    provider_id=uuid4(),
                    external_id="invalid",
                    display_name="Invalid Model",
                )
            )

            await uow.commit()

    async with catalog_unit_of_work(database) as uow:
        assert await uow.providers.list_all() == []


async def test_exception_rolls_back_transaction(
    database: Database,
) -> None:
    with pytest.raises(RuntimeError):
        async with catalog_unit_of_work(database) as uow:
            await uow.providers.add(
                new_provider(),
            )

            raise RuntimeError("Simulated failure")

    async with catalog_unit_of_work(database) as uow:
        assert await uow.providers.list_all() == []


async def test_routes_are_ordered_by_priority(
    database: Database,
) -> None:
    async with catalog_unit_of_work(database) as uow:
        provider = await uow.providers.add(
            new_provider(),
        )

        first = await uow.models.add(
            Model(
                provider_id=provider.id,
                external_id="first",
                display_name="First",
            )
        )

        second = await uow.models.add(
            Model(
                provider_id=provider.id,
                external_id="second",
                display_name="Second",
            )
        )

        await uow.routes.add(
            Route(
                purpose="conversation",
                model_id=second.id,
                priority=10,
            )
        )

        await uow.routes.add(
            Route(
                purpose="conversation",
                model_id=first.id,
                priority=0,
            )
        )

        await uow.commit()

    async with catalog_unit_of_work(database) as uow:
        routes = await uow.routes.list_by_purpose(
            "conversation",
        )

        assert [route.priority for route in routes] == [
            0,
            10,
        ]

        assert routes[0].model_id == first.id
        assert routes[1].model_id == second.id
