import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from vaguito.modules.ai.infrastructure.models import (
    AIModel,
    AIProvider,
    AIRoute,
)


@pytest.fixture
async def models(
    catalog_session: AsyncSession,
) -> tuple[AIModel, AIModel]:
    provider = AIProvider(
        slug="test-provider",
        display_name="Test Provider",
        adapter="test",
    )

    catalog_session.add(provider)
    await catalog_session.flush()

    first = AIModel(
        provider_id=provider.id,
        external_id="first-model",
        display_name="First Model",
    )

    second = AIModel(
        provider_id=provider.id,
        external_id="second-model",
        display_name="Second Model",
    )

    catalog_session.add_all([first, second])
    await catalog_session.flush()

    return first, second


async def test_negative_priority_is_rejected(
    catalog_session: AsyncSession,
    models: tuple[AIModel, AIModel],
) -> None:
    catalog_session.add(
        AIRoute(
            purpose="conversation",
            model_id=models[0].id,
            priority=-1,
        )
    )

    with pytest.raises(IntegrityError):
        await catalog_session.flush()

    await catalog_session.rollback()


async def test_duplicate_priority_is_rejected(
    catalog_session: AsyncSession,
    models: tuple[AIModel, AIModel],
) -> None:
    catalog_session.add_all(
        [
            AIRoute(
                purpose="conversation",
                model_id=models[0].id,
                priority=0,
            ),
            AIRoute(
                purpose="conversation",
                model_id=models[1].id,
                priority=0,
            ),
        ]
    )

    with pytest.raises(IntegrityError):
        await catalog_session.flush()

    await catalog_session.rollback()


async def test_duplicate_model_route_is_rejected(
    catalog_session: AsyncSession,
    models: tuple[AIModel, AIModel],
) -> None:
    catalog_session.add_all(
        [
            AIRoute(
                purpose="conversation",
                model_id=models[0].id,
                priority=0,
            ),
            AIRoute(
                purpose="conversation",
                model_id=models[0].id,
                priority=1,
            ),
        ]
    )

    with pytest.raises(IntegrityError):
        await catalog_session.flush()

    await catalog_session.rollback()


async def test_model_can_serve_multiple_purposes(
    catalog_session: AsyncSession,
    models: tuple[AIModel, AIModel],
) -> None:
    conversation = AIRoute(
        purpose="conversation",
        model_id=models[0].id,
        priority=0,
    )

    reasoning = AIRoute(
        purpose="reasoning",
        model_id=models[0].id,
        priority=0,
    )

    catalog_session.add_all([conversation, reasoning])
    await catalog_session.flush()

    assert conversation.id != reasoning.id
