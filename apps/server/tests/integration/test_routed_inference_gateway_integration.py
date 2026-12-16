from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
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
    ReservationStatus,
)
from vaguito.modules.ai.domain.enums import ModelCapability, RoutePurpose
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    FinishReason,
    MessageRole,
    TextGenerationRequest,
    TextGenerationResponse,
    TextMessage,
    TokenEstimate,
    TokenUsage,
)
from vaguito.modules.ai.domain.routed_execution import RoutedTextExecutionCommand
from vaguito.modules.ai.domain.routing import RoutingRejectionReason, RoutingRequest
from vaguito.modules.ai.infrastructure.models import AIModel, AIProvider, AIRoute
from vaguito.modules.ai.infrastructure.models.economics import AIEconomicLock, AIUsageReservation
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    SQLAlchemyCapabilityRepository,
)
from vaguito.modules.ai.infrastructure.repositories.economics import SQLAlchemyEconomicRepository
from vaguito.modules.ai.infrastructure.routed_execution_composition import (
    build_routed_inference_gateway,
)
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

    def __init__(self, database: Database) -> None:
        self.database = database
        self.calls = 0

    async def generate(
        self, target: ExecutionTarget, request: TextGenerationRequest
    ) -> TextGenerationResponse:
        self.calls += 1
        async with self.database.session() as session:
            status = await session.scalar(select(AIUsageReservation.status))
            assert status == ReservationStatus.DISPATCHED.value
        return TextGenerationResponse(
            text="ok", finish_reason=FinishReason.STOP, usage=TokenUsage(total_tokens=5)
        )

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


async def test_routed_gateway_finalizes_selected_model(routing_database: Database) -> None:
    database = routing_database
    async with database.session() as session:
        provider = AIProvider(slug="test", display_name="Test", adapter="test", enabled=True)
        session.add(provider)
        await session.flush()
        for priority, name in enumerate(("unverified", "free")):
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
    await SQLAlchemyCapabilityRepository(database).append(
        "test",
        "free",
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
    await economics.configure_policy(
        "test",
        "free",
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
    adapter = LocalAdapter(database)
    registry.register_text(adapter, prepare=adapter.prepare)
    gateway = build_routed_inference_gateway(
        database,
        registry=registry,
        estimator=LocalEstimator(),
        settings=RoutingSettings(),
        clock=lambda: NOW,
        timeout_seconds=5,
    )
    request = RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=TextGenerationRequest(
            messages=(TextMessage(role=MessageRole.USER, content="test"),), max_output_tokens=10
        ),
    )
    before = await ledger_state(database)
    result = await gateway.generate_text(
        RoutedTextExecutionCommand(request_id=uuid4(), routing_request=request)
    )
    assert result.execution.external_id == "free"
    assert result.execution.response.text == "ok"
    assert result.execution.reservation.status == ReservationStatus.FINALIZED
    assert result.execution.reservation.reserved_tokens == 20
    assert result.execution.reservation.actual_tokens == 5
    assert adapter.calls == 1
    assert result.decision.rejected_assessments[0].rejection_reasons == (
        RoutingRejectionReason.CAPABILITY_UNVERIFIED,
    )
    after = await ledger_state(database)
    assert before[2] == 0
    assert after[2] == 1
