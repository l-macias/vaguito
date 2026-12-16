from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.engine import Engine
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
    PreparedTextExecution,
)
from vaguito.modules.ai.domain.capabilities import EvidenceDecision, EvidenceKind
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    PolicyDecision,
    QuotaLimits,
)
from vaguito.modules.ai.domain.enums import ModelCapability, RoutePurpose
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    MessageRole,
    TextGenerationRequest,
    TextGenerationResponse,
    TextMessage,
    TokenEstimate,
)
from vaguito.modules.ai.domain.routing import RoutingRejectionReason, RoutingRequest
from vaguito.modules.ai.infrastructure.models import AIModel, AIProvider, AIRoute
from vaguito.modules.ai.infrastructure.models.economics import AIEconomicLock, AIUsageReservation
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    SQLAlchemyCapabilityRepository,
)
from vaguito.modules.ai.infrastructure.repositories.economics import SQLAlchemyEconomicRepository
from vaguito.modules.ai.infrastructure.routing_composition import build_model_router
from vaguito.modules.ai.infrastructure.routing_settings import RoutingSettings

NOW = datetime(2026, 12, 16, tzinfo=UTC)


@pytest.fixture
async def routing_database(migrated_database: None) -> AsyncIterator[Database]:
    database = Database(get_settings().database_url)
    try:
        yield database
    finally:
        await database.close()


class LocalAdapter:
    adapter = "test"

    async def generate(
        self, target: ExecutionTarget, request: TextGenerationRequest
    ) -> TextGenerationResponse:
        raise AssertionError("Routing must never execute an adapter.")

    def prepare(
        self, target: ExecutionTarget, request: TextGenerationRequest
    ) -> PreparedTextExecution:
        async def execute() -> TextGenerationResponse:
            return await self.generate(target, request)

        return execute


class LocalEstimator:
    def estimate(self, target: ExecutionTarget, request: TextGenerationRequest) -> TokenEstimate:
        return TokenEstimate(input_tokens=10, output_tokens=request.max_output_tokens)


async def ledger_state(database: Database) -> tuple[int, datetime | None, int | None]:
    async with database.session() as session:
        lock = await session.get(AIEconomicLock, 1)
        assert lock is not None
        count = await session.scalar(select(func.count()).select_from(AIUsageReservation))
        return lock.revision, lock.last_at, count


async def test_composed_router_selects_free_verified_route_without_writes(
    routing_database: Database,
) -> None:
    database = routing_database
    async with database.session() as session:
        provider = AIProvider(slug="test", display_name="Test", adapter="test", enabled=True)
        session.add(provider)
        await session.flush()
        for priority, name in enumerate(("unverified", "no-policy", "free", "later")):
            model = AIModel(
                provider_id=provider.id,
                external_id=name,
                display_name=name,
                enabled=True,
                available=True,
                supported_operations=["generateContent"],
            )
            session.add(model)
            await session.flush()
            session.add(
                AIRoute(purpose="conversation", model_id=model.id, priority=priority, enabled=True)
            )
        await session.commit()
    capabilities = SQLAlchemyCapabilityRepository(database)
    for name in ("no-policy", "free", "later"):
        await capabilities.append(
            "test",
            name,
            EvidenceDecision(
                capability=ModelCapability.TEXT,
                kind=EvidenceKind.TECHNICAL_PROBE,
                reference="test evidence",
                recorded_at=NOW,
                observed_at=NOW,
                expires_at=NOW + timedelta(hours=1),
            ),
        )
    economics = SQLAlchemyEconomicRepository(database, clock=lambda: NOW)
    await economics.configure_group("test", "shared", QuotaLimits(rpm=10, tpm=1000, rpd=10), False)
    for name in ("free", "later"):
        await economics.configure_policy(
            "test",
            name,
            "shared",
            EconomicOperation.GENERATE_CONTENT,
            PolicyDecision(
                classification=EconomicClassification.FREE_CONFIRMED,
                reference="test policy",
                expires_at=NOW + timedelta(hours=1),
                allow_inference=True,
            ),
        )
    registry = ExecutionRegistry(require_preflight=True)
    adapter = LocalAdapter()
    registry.register_text(adapter, prepare=adapter.prepare)
    router = build_model_router(
        database,
        registry=registry,
        estimator=LocalEstimator(),
        settings=RoutingSettings(),
        clock=lambda: NOW,
    )
    request = RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=TextGenerationRequest(
            messages=(TextMessage(role=MessageRole.USER, content="test"),), max_output_tokens=10
        ),
    )
    before = await ledger_state(database)
    statements: list[str] = []

    def observe(
        _connection: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: bool,
    ) -> None:
        statements.append(statement.lstrip().upper())

    event.listen(Engine, "before_cursor_execute", observe)
    try:
        decision = await router.select(request)
    finally:
        event.remove(Engine, "before_cursor_execute", observe)
    selected = decision.selected_assessment
    assert selected is not None
    assert selected.candidate.external_id == "free"
    assert tuple(a.candidate.external_id for a in decision.eligible_assessments) == (
        "free",
        "later",
    )
    rejected = {a.candidate.external_id: a.rejection_reasons for a in decision.rejected_assessments}
    assert rejected == {
        "unverified": (RoutingRejectionReason.CAPABILITY_UNVERIFIED,),
        "no-policy": (RoutingRejectionReason.ECONOMIC_POLICY_MISSING,),
    }
    assert len([s for s in statements if s.startswith("SELECT")]) == 3
    assert not any(s.startswith(("INSERT", "UPDATE", "DELETE")) for s in statements)
    assert await ledger_state(database) == before
