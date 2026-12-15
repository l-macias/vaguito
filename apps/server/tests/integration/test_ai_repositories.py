from dataclasses import replace
from datetime import UTC
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from vaguito.modules.ai.domain.entities import (
    Model,
    Provider,
    Route,
)
from vaguito.modules.ai.domain.exceptions import (
    CatalogNotFoundError,
    DomainValidationError,
)
from vaguito.modules.ai.infrastructure.repositories.model import (
    SQLAlchemyModelRepository,
)
from vaguito.modules.ai.infrastructure.repositories.provider import (
    SQLAlchemyProviderRepository,
)
from vaguito.modules.ai.infrastructure.repositories.route import (
    SQLAlchemyRouteRepository,
)


@pytest.fixture
async def provider(
    catalog_session: AsyncSession,
) -> Provider:
    repository = SQLAlchemyProviderRepository(
        catalog_session,
    )

    return await repository.add(
        Provider(
            slug="test",
            display_name="Test Provider",
            adapter="test",
        )
    )


@pytest.fixture
async def model(
    catalog_session: AsyncSession,
    provider: Provider,
) -> Model:
    repository = SQLAlchemyModelRepository(
        catalog_session,
    )

    return await repository.add(
        Model(
            provider_id=provider.id,
            external_id="test-model",
            display_name="Test Model",
            capabilities=("text",),
        )
    )


async def test_provider_lookup(
    catalog_session: AsyncSession,
    provider: Provider,
) -> None:
    repository = SQLAlchemyProviderRepository(
        catalog_session,
    )

    assert await repository.get(provider.id) == provider
    assert await repository.get_by_slug("test") == provider
    assert await repository.list_all() == [provider]

    assert await repository.get(uuid4()) is None
    assert await repository.get_by_slug("missing") is None


async def test_provider_update(
    catalog_session: AsyncSession,
    provider: Provider,
) -> None:
    repository = SQLAlchemyProviderRepository(
        catalog_session,
    )

    updated = await repository.update(
        replace(
            provider,
            display_name="Updated",
            enabled=True,
            settings={"timeout": 30},
        )
    )

    assert updated.id == provider.id
    assert updated.display_name == "Updated"
    assert updated.enabled is True
    assert updated.settings == {"timeout": 30}

    stored = await repository.get(provider.id)

    assert stored == updated


async def test_provider_mapping_uses_utc(
    provider: Provider,
) -> None:
    assert provider.created_at is not None
    assert provider.updated_at is not None

    assert provider.created_at.tzinfo == UTC
    assert provider.updated_at.tzinfo == UTC


async def test_provider_settings_are_not_shared(
    catalog_session: AsyncSession,
    provider: Provider,
) -> None:
    repository = SQLAlchemyProviderRepository(
        catalog_session,
    )

    provider.settings["local_only"] = True

    stored = await repository.get(provider.id)

    assert stored is not None
    assert stored.settings == {}


async def test_provider_identity_cannot_change(
    catalog_session: AsyncSession,
    provider: Provider,
) -> None:
    repository = SQLAlchemyProviderRepository(
        catalog_session,
    )

    with pytest.raises(DomainValidationError):
        await repository.update(replace(provider, adapter="different"))


async def test_model_lookup(
    catalog_session: AsyncSession,
    provider: Provider,
    model: Model,
) -> None:
    repository = SQLAlchemyModelRepository(
        catalog_session,
    )

    assert await repository.get(model.id) == model

    assert (
        await repository.get_by_external_id(
            provider.id,
            model.external_id,
        )
        == model
    )

    assert await repository.list_by_provider(
        provider.id,
    ) == [model]

    assert await repository.get(uuid4()) is None

    assert (
        await repository.get_by_external_id(
            provider.id,
            "missing",
        )
        is None
    )


async def test_model_update(
    catalog_session: AsyncSession,
    model: Model,
) -> None:
    repository = SQLAlchemyModelRepository(
        catalog_session,
    )

    updated = await repository.update(
        replace(
            model,
            enabled=True,
            available=True,
            capabilities=("text", "tool_calling"),
        )
    )

    assert updated.id == model.id
    assert updated.enabled is True
    assert updated.available is True
    assert updated.capabilities == (
        "text",
        "tool_calling",
    )


async def test_model_identity_cannot_change(
    catalog_session: AsyncSession,
    model: Model,
) -> None:
    repository = SQLAlchemyModelRepository(
        catalog_session,
    )

    with pytest.raises(DomainValidationError):
        await repository.update(replace(model, external_id="different"))


async def test_missing_provider_cannot_be_updated(
    catalog_session: AsyncSession,
    provider: Provider,
) -> None:
    repository = SQLAlchemyProviderRepository(
        catalog_session,
    )

    with pytest.raises(CatalogNotFoundError):
        await repository.update(replace(provider, id=uuid4()))


async def test_missing_model_cannot_be_updated(
    catalog_session: AsyncSession,
    model: Model,
) -> None:
    repository = SQLAlchemyModelRepository(
        catalog_session,
    )

    with pytest.raises(CatalogNotFoundError):
        await repository.update(replace(model, id=uuid4()))


async def test_missing_route_cannot_be_updated(
    catalog_session: AsyncSession,
    model: Model,
) -> None:
    repository = SQLAlchemyRouteRepository(
        catalog_session,
    )

    route = Route(
        purpose="conversation",
        model_id=model.id,
        priority=0,
    )

    with pytest.raises(CatalogNotFoundError):
        await repository.update(route)


async def test_route_update(
    catalog_session: AsyncSession,
    model: Model,
) -> None:
    repository = SQLAlchemyRouteRepository(
        catalog_session,
    )

    route = await repository.add(
        Route(
            purpose="conversation",
            model_id=model.id,
            priority=0,
        )
    )

    updated = await repository.update(replace(route, priority=5, enabled=True))

    assert updated.id == route.id
    assert updated.priority == 5
    assert updated.enabled is True
    assert await repository.get(route.id) == updated
    assert await repository.get(uuid4()) is None


async def test_route_identity_cannot_change(
    catalog_session: AsyncSession,
    model: Model,
) -> None:
    repository = SQLAlchemyRouteRepository(
        catalog_session,
    )

    route = await repository.add(
        Route(
            purpose="conversation",
            model_id=model.id,
            priority=0,
        )
    )

    with pytest.raises(DomainValidationError):
        await repository.update(replace(route, purpose="reasoning"))
