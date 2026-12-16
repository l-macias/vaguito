from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.capabilities import EvidenceKind
from vaguito.modules.ai.domain.enums import RoutePurpose
from vaguito.modules.ai.domain.inference import MessageRole, TextGenerationRequest, TextMessage
from vaguito.modules.ai.domain.routing import RoutingCandidate, RoutingContractError, RoutingRequest
from vaguito.modules.ai.domain.technical_eligibility import RoutingSnapshotReader
from vaguito.modules.ai.infrastructure.models import AIModel, AIProvider, AIRoute
from vaguito.modules.ai.infrastructure.models.capability_evidence import AICapabilityEvidence
from vaguito.modules.ai.infrastructure.repositories.routing_candidates import (
    SQLAlchemyRoutingCandidateSource,
)
from vaguito.modules.ai.infrastructure.repositories.routing_snapshots import (
    SQLAlchemyRoutingSnapshotRepository,
)


@pytest.fixture
async def routing_database(migrated_database: None) -> AsyncIterator[Database]:
    database = Database(get_settings().database_url)
    try:
        yield database
    finally:
        await database.close()


def make_request() -> RoutingRequest:
    return RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=TextGenerationRequest(
            messages=(TextMessage(role=MessageRole.USER, content="Test"),),
            max_output_tokens=128,
        ),
    )


async def seed(database: Database, number: int, *, with_evidence: bool = True) -> UUID:
    now = datetime(2026, 12, 16, 15, tzinfo=UTC)
    async with database.session() as session:
        provider = AIProvider(
            slug=f"provider-{number}",
            display_name="Test",
            adapter="test",
            enabled=True,
            catalog_revision=4,
        )
        session.add(provider)
        await session.flush()
        model = AIModel(
            provider_id=provider.id,
            external_id=f"model-{number}",
            display_name="Test",
            enabled=True,
            available=True,
            supported_operations=["generateContent"],
        )
        session.add(model)
        await session.flush()
        route = AIRoute(purpose="conversation", model_id=model.id, priority=number, enabled=True)
        session.add(route)
        if with_evidence:
            for revision, capability, kind in (
                (1, "text", EvidenceKind.TECHNICAL_PROBE),
                (2, "vision", EvidenceKind.TECHNICAL_PROBE),
                (3, "text", EvidenceKind.REVOCATION),
            ):
                session.add(
                    AICapabilityEvidence(
                        model_id=model.id,
                        revision=revision,
                        capability=capability,
                        kind=kind.value,
                        reference=f"test-{revision}",
                        recorded_at=now,
                        observed_at=None if kind == EvidenceKind.REVOCATION else now,
                        expires_at=None
                        if kind == EvidenceKind.REVOCATION
                        else now + timedelta(hours=1),
                    )
                )
        await session.flush()
        route_id = route.id
        await session.commit()
        return route_id


async def discover(database: Database) -> tuple[RoutingCandidate, ...]:
    return await SQLAlchemyRoutingCandidateSource(database, max_candidates=10).discover(
        make_request()
    )


def reader(database: Database) -> RoutingSnapshotReader:
    return SQLAlchemyRoutingSnapshotRepository(database, max_candidates=10)


async def test_loads_latest_evidence_for_each_model_in_one_query(
    routing_database: Database,
) -> None:
    first = await seed(routing_database, 1)
    second = await seed(routing_database, 2)
    candidates = await discover(routing_database)
    statements: list[str] = []

    def observe(
        _connection: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: bool,
    ) -> None:
        statements.append(statement)

    event.listen(Engine, "before_cursor_execute", observe)
    try:
        snapshots = await reader(routing_database).load_many(candidates)
    finally:
        event.remove(Engine, "before_cursor_execute", observe)

    selects = [
        statement for statement in statements if statement.lstrip().upper().startswith("SELECT")
    ]
    assert len(selects) == 1
    assert set(snapshots) == {first, second}
    for route_id, snapshot in snapshots.items():
        assert snapshot.route.id == route_id
        assert snapshot.target.catalog_revision == 4
        assert snapshot.route.enabled
        assert {e.revision for e in snapshot.evidence} == {2, 3}
        assert all(e.model_id == snapshot.target.model.id for e in snapshot.evidence)
        assert any(e.decision.kind == EvidenceKind.REVOCATION for e in snapshot.evidence)
    assert not any(
        statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
        for statement in statements
    )


async def test_missing_evidence_preserves_route(routing_database: Database) -> None:
    route_id = await seed(routing_database, 1, with_evidence=False)
    snapshots = await reader(routing_database).load_many(await discover(routing_database))
    assert snapshots[route_id].evidence == ()


async def test_route_change_visible_without_revision_change(routing_database: Database) -> None:
    route_id = await seed(routing_database, 1)
    candidates = await discover(routing_database)
    async with routing_database.session() as session:
        route = await session.get(AIRoute, route_id)
        assert route is not None
        route.priority = 9
        route.enabled = False
        await session.commit()
    snapshots = await reader(routing_database).load_many(candidates)
    assert snapshots[route_id].route.priority == 9
    assert not snapshots[route_id].route.enabled
    assert snapshots[route_id].target.catalog_revision == candidates[0].catalog_revision


async def test_deleted_route_is_missing(routing_database: Database) -> None:
    route_id = await seed(routing_database, 1)
    candidates = await discover(routing_database)
    async with routing_database.session() as session:
        route = await session.get(AIRoute, route_id)
        assert route is not None
        await session.delete(route)
        await session.commit()
    assert not await reader(routing_database).load_many(candidates)


async def test_empty_batch_returns_empty_mapping(routing_database: Database) -> None:
    assert not await reader(routing_database).load_many(())


async def test_snapshot_limit_is_explicit(routing_database: Database) -> None:
    await seed(routing_database, 1)
    await seed(routing_database, 2)
    source = SQLAlchemyRoutingSnapshotRepository(routing_database, max_candidates=1)
    with pytest.raises(RoutingContractError, match="limit exceeded"):
        await source.load_many(await discover(routing_database))
