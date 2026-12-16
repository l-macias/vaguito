from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import cast
from uuid import UUID

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine
from vaguito.infrastructure.database.base import Base
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.enums import RoutePurpose
from vaguito.modules.ai.domain.inference import (
    MessageRole,
    TextGenerationRequest,
    TextMessage,
)
from vaguito.modules.ai.domain.routing import (
    RoutingCandidateSource,
    RoutingRequest,
)
from vaguito.modules.ai.infrastructure.models import (
    AIModel,
    AIProvider,
    AIRoute,
)
from vaguito.modules.ai.infrastructure.repositories.routing_candidates import (
    RoutingCandidateLimitExceeded,
    SQLAlchemyRoutingCandidateSource,
)


@dataclass(frozen=True, slots=True)
class CatalogSeed:
    provider_id: UUID
    model_id: UUID
    route_id: UUID


@pytest.fixture
async def routing_database(
    tmp_path: Path,
) -> AsyncIterator[Database]:
    database_path = tmp_path / "routing-candidates.db"

    database_url = f"sqlite+aiosqlite:///{database_path.as_posix()}"

    setup_engine = create_async_engine(database_url)

    tables = [
        Base.metadata.tables["ai_providers"],
        Base.metadata.tables["ai_models"],
        Base.metadata.tables["ai_routes"],
    ]

    try:
        async with setup_engine.begin() as connection:
            await connection.run_sync(
                Base.metadata.create_all,
                tables=tables,
            )
    finally:
        await setup_engine.dispose()

    database = Database(database_url)

    try:
        yield database
    finally:
        await database.close()


def make_request(
    purpose: RoutePurpose = RoutePurpose.CONVERSATION,
) -> RoutingRequest:
    return RoutingRequest(
        purpose=purpose,
        request=TextGenerationRequest(
            messages=(
                TextMessage(
                    role=MessageRole.USER,
                    content="Hello Vaguito",
                ),
            ),
            max_output_tokens=128,
        ),
    )


def make_source(
    database: Database,
    *,
    max_candidates: int = 100,
) -> RoutingCandidateSource:
    return SQLAlchemyRoutingCandidateSource(
        database,
        max_candidates=max_candidates,
    )


async def seed_candidate(
    database: Database,
    *,
    suffix: str,
    priority: int,
    purpose: RoutePurpose = RoutePurpose.CONVERSATION,
    provider_enabled: bool = True,
    model_enabled: bool = True,
    model_available: bool = True,
    route_enabled: bool = True,
    catalog_revision: int = 0,
) -> CatalogSeed:
    async with database.session() as session:
        provider = AIProvider(
            slug=f"provider-{suffix}",
            display_name=f"Provider {suffix}",
            adapter="test",
            enabled=provider_enabled,
            catalog_revision=catalog_revision,
        )

        session.add(provider)
        await session.flush()

        model = AIModel(
            provider_id=provider.id,
            external_id=f"models/model-{suffix}",
            display_name=f"Model {suffix}",
            enabled=model_enabled,
            available=model_available,
            supported_operations=["generateContent"],
        )

        session.add(model)
        await session.flush()

        route = AIRoute(
            purpose=purpose.value,
            model_id=model.id,
            priority=priority,
            enabled=route_enabled,
        )

        session.add(route)
        await session.flush()

        seed = CatalogSeed(
            provider_id=provider.id,
            model_id=model.id,
            route_id=route.id,
        )

        await session.commit()

        return seed


async def count_catalog_records(
    database: Database,
) -> tuple[int, int, int]:
    async with database.session() as session:
        providers = await session.scalar(select(func.count()).select_from(AIProvider))

        models = await session.scalar(select(func.count()).select_from(AIModel))

        routes = await session.scalar(select(func.count()).select_from(AIRoute))

    return (
        int(providers or 0),
        int(models or 0),
        int(routes or 0),
    )


async def test_empty_catalog_returns_no_candidates(
    routing_database: Database,
) -> None:
    source = make_source(routing_database)

    candidates = await source.discover(make_request())

    assert candidates == ()


async def test_discovery_preserves_candidate_identity(
    routing_database: Database,
) -> None:
    seed = await seed_candidate(
        routing_database,
        suffix="first",
        priority=7,
        catalog_revision=12,
    )

    source = make_source(routing_database)

    candidates = await source.discover(make_request())

    assert len(candidates) == 1

    candidate = candidates[0]

    assert candidate.route_id == seed.route_id
    assert candidate.provider_id == seed.provider_id
    assert candidate.model_id == seed.model_id
    assert candidate.provider_slug == "provider-first"
    assert candidate.external_id == "models/model-first"
    assert candidate.priority == 7
    assert candidate.catalog_revision == 12


async def test_discovery_filters_by_route_purpose(
    routing_database: Database,
) -> None:
    conversation = await seed_candidate(
        routing_database,
        suffix="conversation",
        priority=0,
        purpose=RoutePurpose.CONVERSATION,
    )

    reasoning = await seed_candidate(
        routing_database,
        suffix="reasoning",
        priority=0,
        purpose=RoutePurpose.REASONING,
    )

    source = make_source(routing_database)

    conversation_candidates = await source.discover(make_request(RoutePurpose.CONVERSATION))

    reasoning_candidates = await source.discover(make_request(RoutePurpose.REASONING))

    assert len(conversation_candidates) == 1
    assert len(reasoning_candidates) == 1

    assert conversation_candidates[0].route_id == conversation.route_id

    assert reasoning_candidates[0].route_id == reasoning.route_id


async def test_discovery_returns_empty_for_unknown_routes(
    routing_database: Database,
) -> None:
    await seed_candidate(
        routing_database,
        suffix="conversation",
        priority=0,
    )

    source = make_source(routing_database)

    candidates = await source.discover(make_request(RoutePurpose.VOICE))

    assert candidates == ()


async def test_discovery_orders_candidates_by_priority(
    routing_database: Database,
) -> None:
    low = await seed_candidate(
        routing_database,
        suffix="low",
        priority=30,
    )

    high = await seed_candidate(
        routing_database,
        suffix="high",
        priority=0,
    )

    medium = await seed_candidate(
        routing_database,
        suffix="medium",
        priority=10,
    )

    source = make_source(routing_database)

    candidates = await source.discover(make_request())

    assert tuple(candidate.priority for candidate in candidates) == (0, 10, 30)

    assert tuple(candidate.route_id for candidate in candidates) == (
        high.route_id,
        medium.route_id,
        low.route_id,
    )


async def test_discovery_supports_multiple_providers(
    routing_database: Database,
) -> None:
    first = await seed_candidate(
        routing_database,
        suffix="first",
        priority=0,
        catalog_revision=5,
    )

    second = await seed_candidate(
        routing_database,
        suffix="second",
        priority=1,
        catalog_revision=20,
    )

    source = make_source(routing_database)

    candidates = await source.discover(make_request())

    assert len(candidates) == 2

    assert candidates[0].provider_id == first.provider_id
    assert candidates[1].provider_id == second.provider_id

    assert candidates[0].catalog_revision == 5
    assert candidates[1].catalog_revision == 20


async def test_discovery_supports_multiple_models_per_provider(
    routing_database: Database,
) -> None:
    first = await seed_candidate(
        routing_database,
        suffix="shared",
        priority=0,
        catalog_revision=8,
    )

    async with routing_database.session() as session:
        model = AIModel(
            provider_id=first.provider_id,
            external_id="models/second-model",
            display_name="Second Model",
            enabled=True,
            available=True,
        )

        session.add(model)
        await session.flush()

        route = AIRoute(
            purpose=RoutePurpose.CONVERSATION.value,
            model_id=model.id,
            priority=1,
            enabled=True,
        )

        session.add(route)
        await session.flush()

        second_model_id = model.id
        second_route_id = route.id

        await session.commit()

    source = make_source(routing_database)

    candidates = await source.discover(make_request())

    assert len(candidates) == 2

    assert candidates[0].provider_id == candidates[1].provider_id == first.provider_id

    assert candidates[0].model_id == first.model_id
    assert candidates[1].model_id == second_model_id
    assert candidates[1].route_id == second_route_id

    assert all(candidate.catalog_revision == 8 for candidate in candidates)


@pytest.mark.parametrize(
    (
        "provider_enabled",
        "model_enabled",
        "model_available",
        "route_enabled",
    ),
    [
        (False, True, True, True),
        (True, False, True, True),
        (True, True, False, True),
        (True, True, True, False),
        (False, False, False, False),
    ],
)
async def test_discovery_includes_inactive_candidates(
    routing_database: Database,
    provider_enabled: bool,
    model_enabled: bool,
    model_available: bool,
    route_enabled: bool,
) -> None:
    seed = await seed_candidate(
        routing_database,
        suffix="inactive",
        priority=0,
        provider_enabled=provider_enabled,
        model_enabled=model_enabled,
        model_available=model_available,
        route_enabled=route_enabled,
    )

    source = make_source(routing_database)

    candidates = await source.discover(make_request())

    assert len(candidates) == 1
    assert candidates[0].route_id == seed.route_id


async def test_discovery_accepts_exact_candidate_limit(
    routing_database: Database,
) -> None:
    await seed_candidate(
        routing_database,
        suffix="first",
        priority=0,
    )

    await seed_candidate(
        routing_database,
        suffix="second",
        priority=1,
    )

    source = make_source(
        routing_database,
        max_candidates=2,
    )

    candidates = await source.discover(make_request())

    assert len(candidates) == 2


async def test_discovery_rejects_candidate_limit_overflow(
    routing_database: Database,
) -> None:
    await seed_candidate(
        routing_database,
        suffix="first",
        priority=0,
    )

    await seed_candidate(
        routing_database,
        suffix="second",
        priority=1,
    )

    source = make_source(
        routing_database,
        max_candidates=1,
    )

    with pytest.raises(
        RoutingCandidateLimitExceeded,
        match="candidate limit exceeded",
    ):
        await source.discover(make_request())


async def test_candidate_limit_is_scoped_to_requested_purpose(
    routing_database: Database,
) -> None:
    await seed_candidate(
        routing_database,
        suffix="conversation",
        priority=0,
        purpose=RoutePurpose.CONVERSATION,
    )

    await seed_candidate(
        routing_database,
        suffix="reasoning",
        priority=0,
        purpose=RoutePurpose.REASONING,
    )

    source = make_source(
        routing_database,
        max_candidates=1,
    )

    candidates = await source.discover(make_request())

    assert len(candidates) == 1


@pytest.mark.parametrize(
    "invalid_limit",
    [0, -1, -100, True, False, 1.5, "10", None],
)
def test_source_rejects_invalid_candidate_limits(
    routing_database: Database,
    invalid_limit: object,
) -> None:
    with pytest.raises(
        ValueError,
        match="must be a positive integer",
    ):
        SQLAlchemyRoutingCandidateSource(
            routing_database,
            max_candidates=cast(int, invalid_limit),
        )


async def test_discovery_reads_latest_catalog_revision(
    routing_database: Database,
) -> None:
    seed = await seed_candidate(
        routing_database,
        suffix="revision",
        priority=0,
        catalog_revision=3,
    )

    source = make_source(routing_database)

    before = await source.discover(make_request())

    async with routing_database.session() as session:
        provider = await session.get(
            AIProvider,
            seed.provider_id,
        )

        assert provider is not None

        provider.catalog_revision = 4

        await session.commit()

    after = await source.discover(make_request())

    assert before[0].catalog_revision == 3
    assert after[0].catalog_revision == 4

    assert before[0].route_id == after[0].route_id


async def test_discovery_reads_updated_route_priority(
    routing_database: Database,
) -> None:
    seed = await seed_candidate(
        routing_database,
        suffix="priority",
        priority=10,
    )

    source = make_source(routing_database)

    before = await source.discover(make_request())

    async with routing_database.session() as session:
        route = await session.get(
            AIRoute,
            seed.route_id,
        )

        assert route is not None

        route.priority = 2

        await session.commit()

    after = await source.discover(make_request())

    assert before[0].priority == 10
    assert after[0].priority == 2

    assert before[0].route_id == after[0].route_id


async def test_discovery_is_repeatable(
    routing_database: Database,
) -> None:
    await seed_candidate(
        routing_database,
        suffix="first",
        priority=1,
    )

    await seed_candidate(
        routing_database,
        suffix="second",
        priority=0,
    )

    source = make_source(routing_database)

    first_result = await source.discover(make_request())
    second_result = await source.discover(make_request())

    assert first_result == second_result


async def test_discovery_preserves_catalog_state(
    routing_database: Database,
) -> None:
    seed = await seed_candidate(
        routing_database,
        suffix="readonly",
        priority=7,
        catalog_revision=9,
        provider_enabled=False,
        model_enabled=False,
        model_available=False,
        route_enabled=False,
    )

    before = await count_catalog_records(routing_database)

    source = make_source(routing_database)

    await source.discover(make_request())
    await source.discover(make_request())

    after = await count_catalog_records(routing_database)

    assert before == after == (1, 1, 1)

    async with routing_database.session() as session:
        provider = await session.get(
            AIProvider,
            seed.provider_id,
        )

        model = await session.get(
            AIModel,
            seed.model_id,
        )

        route = await session.get(
            AIRoute,
            seed.route_id,
        )

        assert provider is not None
        assert model is not None
        assert route is not None

        assert provider.catalog_revision == 9
        assert provider.enabled is False

        assert model.enabled is False
        assert model.available is False

        assert route.enabled is False
        assert route.priority == 7
