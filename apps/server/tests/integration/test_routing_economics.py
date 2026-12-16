from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    ExecutionMode,
    PolicyDecision,
    QuotaLimits,
    UsageRequest,
)
from vaguito.modules.ai.domain.enums import RoutePurpose
from vaguito.modules.ai.domain.inference import MessageRole, TextGenerationRequest, TextMessage
from vaguito.modules.ai.domain.routing import RoutingRequest
from vaguito.modules.ai.infrastructure.models import AIModel, AIProvider, AIRoute
from vaguito.modules.ai.infrastructure.models.economics import AIEconomicLock, AIUsageReservation
from vaguito.modules.ai.infrastructure.repositories.economics import SQLAlchemyEconomicRepository
from vaguito.modules.ai.infrastructure.repositories.routing_candidates import (
    SQLAlchemyRoutingCandidateSource,
)
from vaguito.modules.ai.infrastructure.repositories.routing_economics import (
    SQLAlchemyRoutingEconomicRepository,
)

NOW = datetime(2026, 12, 16, tzinfo=UTC)


@pytest.fixture
async def database(migrated_database: None) -> AsyncIterator[Database]:
    db = Database(get_settings().database_url)
    try:
        yield db
    finally:
        await db.close()


async def test_shared_group_windows_and_read_only(database: Database) -> None:
    async with database.session() as session:
        provider = AIProvider(slug="fake", display_name="Fake", adapter="fake", enabled=True)
        session.add(provider)
        await session.flush()
        for priority, name in enumerate(("a", "b", "missing")):
            model = AIModel(
                provider_id=provider.id,
                external_id=name,
                display_name=name,
                enabled=True,
                available=True,
            )
            session.add(model)
            await session.flush()
            session.add(
                AIRoute(purpose="conversation", model_id=model.id, priority=priority, enabled=True)
            )
        await session.commit()
    repo = SQLAlchemyEconomicRepository(database, clock=lambda: NOW)
    await repo.configure_group("fake", "shared", QuotaLimits(rpm=20, tpm=1000, rpd=20), False)
    for name in ("a", "b"):
        await repo.configure_policy(
            "fake",
            name,
            "shared",
            EconomicOperation.GENERATE_CONTENT,
            PolicyDecision(
                classification=EconomicClassification.FREE_CONFIRMED,
                reference="test",
                expires_at=NOW + timedelta(days=2),
                allow_inference=True,
            ),
        )
    usage = UsageRequest(
        operation=EconomicOperation.GENERATE_CONTENT,
        mode=ExecutionMode.INFERENCE,
        estimated_tokens=100,
    )
    recent = await repo.reserve("fake", "a", usage)
    await repo.dispatch(recent.id)
    await repo.finalize(recent.id, 10)
    cancelled = await repo.reserve("fake", "b", usage)
    await repo.cancel(cancelled.id)
    # Seed boundary rows directly: the writer intentionally disallows moving its clock backwards.
    async with database.session() as session:
        for age, status in (
            (timedelta(seconds=60), "dispatched"),
            (timedelta(hours=24), "finalized"),
            (timedelta(days=2), "dispatched"),
        ):
            at = NOW - age
            session.add(
                AIUsageReservation(
                    id=uuid4(),
                    model_id=recent.model_id,
                    group_id=recent.group_id,
                    policy_id=recent.policy_id,
                    policy_revision=recent.policy_revision,
                    group_revision=recent.group_revision,
                    operation=usage.operation.value,
                    mode=usage.mode.value,
                    status=status,
                    reserved_tokens=100,
                    accounted_tokens=100,
                    actual_tokens=10 if status == "finalized" else None,
                    created_at=at,
                    accounted_at=at,
                    dispatched_at=at,
                    finalized_at=at if status == "finalized" else None,
                )
            )
        await session.commit()
        lock = await session.get(AIEconomicLock, 1)
        assert lock is not None
        before = (
            lock.revision,
            lock.last_at,
            await session.scalar(select(func.count()).select_from(AIUsageReservation)),
        )
    request = RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=TextGenerationRequest(
            messages=(TextMessage(role=MessageRole.USER, content="test"),), max_output_tokens=10
        ),
    )
    candidates = await SQLAlchemyRoutingCandidateSource(database, max_candidates=10).discover(
        request
    )
    reader = SQLAlchemyRoutingEconomicRepository(database, max_candidates=10)
    snapshots = await reader.load_many(candidates, NOW)
    assert len(snapshots) == 3
    a, b, missing = (snapshots[c.route_id] for c in candidates)
    assert a.group == b.group
    assert a.consumption == b.consumption
    assert a.consumption.minute_requests == 1
    assert a.consumption.minute_tokens == 100
    assert a.consumption.daily_requests == 2
    assert a.stale_dispatch and b.stale_dispatch
    assert missing.policy is None and missing.group is None
    assert missing.consumption.minute_tokens == 0
    assert a.coordination_available
    async with database.session() as session:
        lock = await session.get(AIEconomicLock, 1)
        assert lock is not None
        after = (
            lock.revision,
            lock.last_at,
            await session.scalar(select(func.count()).select_from(AIUsageReservation)),
        )
    assert before == after
