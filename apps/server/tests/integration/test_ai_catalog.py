from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from vaguito.modules.ai.infrastructure.models import (
    AIModel,
    AIProvider,
    AIRoute,
)


async def create_provider(
    session: AsyncSession,
    slug: str = "test-provider",
) -> AIProvider:
    provider = AIProvider(
        slug=slug,
        display_name="Test Provider",
        adapter="test",
    )
    session.add(provider)
    await session.flush()
    return provider


async def create_model(
    session: AsyncSession,
    provider_id: UUID,
    external_id: str = "test-model",
) -> AIModel:
    model = AIModel(
        provider_id=provider_id,
        external_id=external_id,
        display_name="Test Model",
    )
    session.add(model)
    await session.flush()
    return model


async def test_provider_defaults(
    catalog_session: AsyncSession,
) -> None:
    provider = await create_provider(catalog_session)

    assert isinstance(provider.id, UUID)
    assert provider.enabled is False
    assert provider.settings == {}
    assert provider.created_at is not None
    assert provider.updated_at is not None


async def test_duplicate_provider_is_rejected(
    catalog_session: AsyncSession,
) -> None:
    await create_provider(catalog_session)

    with pytest.raises(IntegrityError):
        await create_provider(catalog_session)

    await catalog_session.rollback()


async def test_model_defaults(
    catalog_session: AsyncSession,
) -> None:
    provider = await create_provider(catalog_session)
    model = await create_model(catalog_session, provider.id)

    assert model.enabled is False
    assert model.available is False
    assert model.capabilities == []


async def test_duplicate_model_is_rejected(
    catalog_session: AsyncSession,
) -> None:
    provider = await create_provider(catalog_session)
    provider_id = provider.id

    await create_model(catalog_session, provider_id)

    with pytest.raises(IntegrityError):
        await create_model(catalog_session, provider_id)

    await catalog_session.rollback()


async def test_same_model_in_different_providers(
    catalog_session: AsyncSession,
) -> None:
    first = await create_provider(catalog_session, "first")
    second = await create_provider(catalog_session, "second")

    first_model = await create_model(catalog_session, first.id)
    second_model = await create_model(catalog_session, second.id)

    assert first_model.external_id == second_model.external_id
    assert first_model.id != second_model.id


async def test_model_requires_existing_provider(
    catalog_session: AsyncSession,
) -> None:
    with pytest.raises(IntegrityError):
        await create_model(catalog_session, uuid4())

    await catalog_session.rollback()


async def test_provider_is_persisted(
    catalog_session: AsyncSession,
) -> None:
    provider = await create_provider(catalog_session)
    provider_id = provider.id

    await catalog_session.commit()
    catalog_session.expunge_all()

    result = await catalog_session.execute(select(AIProvider).where(AIProvider.id == provider_id))

    assert result.scalar_one().slug == "test-provider"


async def test_provider_rollback(
    catalog_session: AsyncSession,
) -> None:
    await create_provider(catalog_session)
    await catalog_session.rollback()

    result = await catalog_session.execute(select(AIProvider))

    assert result.scalars().all() == []


async def test_route_defaults(
    catalog_session: AsyncSession,
) -> None:
    provider = await create_provider(catalog_session)
    model = await create_model(catalog_session, provider.id)

    route = AIRoute(
        purpose="conversation",
        model_id=model.id,
        priority=0,
    )

    catalog_session.add(route)
    await catalog_session.flush()

    assert route.enabled is False


async def test_route_requires_existing_model(
    catalog_session: AsyncSession,
) -> None:
    route = AIRoute(
        purpose="conversation",
        model_id=uuid4(),
        priority=0,
    )

    catalog_session.add(route)

    with pytest.raises(IntegrityError):
        await catalog_session.flush()

    await catalog_session.rollback()
