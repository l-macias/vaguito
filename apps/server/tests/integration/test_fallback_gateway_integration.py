from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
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
from vaguito.modules.ai.domain.fallback import (
    ExecutionFailurePhase,
    FallbackDecision,
    FallbackFailureReason,
)
from vaguito.modules.ai.domain.fallback_execution import FallbackStoppedError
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
from vaguito.modules.ai.domain.provider_errors import CredentialNotFoundError
from vaguito.modules.ai.domain.routed_execution import (
    NoEligibleModelError,
    RoutedTextExecutionCommand,
)
from vaguito.modules.ai.domain.routing import RoutingRequest
from vaguito.modules.ai.infrastructure.fallback_composition import build_fallback_gateway
from vaguito.modules.ai.infrastructure.fallback_settings import FallbackSettings
from vaguito.modules.ai.infrastructure.models import AIModel, AIProvider, AIRoute
from vaguito.modules.ai.infrastructure.models.economics import AIUsageReservation
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    SQLAlchemyCapabilityRepository,
)
from vaguito.modules.ai.infrastructure.repositories.economics import SQLAlchemyEconomicRepository
from vaguito.modules.ai.infrastructure.routing_settings import RoutingSettings

NOW = datetime(2026, 12, 16, tzinfo=UTC)


@pytest.fixture
async def fallback_database(migrated_database: None) -> AsyncIterator[Database]:
    database = Database(get_settings().database_url)
    try:
        yield database
    finally:
        await database.close()


class LocalEstimator:
    def estimate(self, target: ExecutionTarget, request: TextGenerationRequest) -> TokenEstimate:
        return TokenEstimate(input_tokens=10, output_tokens=request.max_output_tokens)


class LocalAdapter:
    adapter = "test"

    def __init__(self, database: Database, scenario: str) -> None:
        self.database = database
        self.scenario = scenario
        self.preparations: dict[str, int] = {}
        self.calls: list[str] = []

    def prepare(
        self, target: ExecutionTarget, request: TextGenerationRequest
    ) -> PreparedTextExecution:
        name = target.model.external_id
        count = self.preparations.get(name, 0) + 1
        self.preparations[name] = count
        # First preparation occurs during routing. Simulate credential loss afterwards.
        if name == "first" and count > 1 and self.scenario in {"fallback", "limit", "paid"}:
            raise CredentialNotFoundError("test credential unavailable")

        async def execute() -> TextGenerationResponse:
            return await self.generate(target, request)

        return execute

    async def generate(
        self, target: ExecutionTarget, request: TextGenerationRequest
    ) -> TextGenerationResponse:
        self.calls.append(target.model.external_id)
        async with self.database.session() as session:
            records = (await session.scalars(select(AIUsageReservation))).all()
            assert len(records) == 1
            assert records[0].status == ReservationStatus.DISPATCHED.value
            assert records[0].model_id == target.model.id
        if self.scenario == "timeout":
            raise TimeoutError("simulated timeout")
        return TextGenerationResponse(
            text="ok", finish_reason=FinishReason.STOP, usage=TokenUsage(total_tokens=5)
        )


async def seed(database: Database, scenario: str) -> None:
    async with database.session() as session:
        provider = AIProvider(slug="test", display_name="Test", adapter="test", enabled=True)
        session.add(provider)
        await session.flush()
        for priority, name in enumerate(("first", "second")):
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
                AIRoute(
                    purpose="conversation",
                    model_id=model.id,
                    priority=priority,
                    enabled=scenario != "empty",
                )
            )
        await session.commit()
    economics = SQLAlchemyEconomicRepository(database, clock=lambda: NOW)
    await economics.configure_group("test", "shared", QuotaLimits(rpm=10, tpm=1000, rpd=10), False)
    for name in ("first", "second"):
        await SQLAlchemyCapabilityRepository(database).append(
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
        paid = scenario == "paid" and name == "second"
        await economics.configure_policy(
            "test",
            name,
            "shared",
            EconomicOperation.GENERATE_CONTENT,
            PolicyDecision(
                classification=EconomicClassification.PAID
                if paid
                else EconomicClassification.FREE_CONFIRMED,
                reference="test policy",
                expires_at=NOW + timedelta(hours=1),
                allow_inference=not paid,
            ),
        )


@pytest.mark.parametrize(
    "scenario", ["success", "fallback", "limit", "timeout", "empty", "paid", "duplicate"]
)
async def test_composed_fallback(fallback_database: Database, scenario: str) -> None:
    database = fallback_database
    await seed(database, scenario)
    adapter = LocalAdapter(database, scenario)
    registry = ExecutionRegistry(require_preflight=True)
    registry.register_text(adapter, prepare=adapter.prepare)
    gateway = build_fallback_gateway(
        database,
        registry=registry,
        estimator=LocalEstimator(),
        settings=RoutingSettings(ai_routing_max_candidates=10),
        fallback_settings=FallbackSettings(
            ai_fallback_max_attempts=1 if scenario == "limit" else 2
        ),
        clock=lambda: NOW,
        timeout_seconds=5,
    )
    command = RoutedTextExecutionCommand(
        request_id=uuid4(),
        routing_request=RoutingRequest(
            purpose=RoutePurpose.CONVERSATION,
            request=TextGenerationRequest(
                messages=(TextMessage(role=MessageRole.USER, content="test"),),
                max_output_tokens=10,
            ),
        ),
    )
    if scenario == "empty":
        with pytest.raises(NoEligibleModelError):
            await gateway.generate_text(command)
        assert not adapter.calls
    elif scenario in {"limit", "timeout", "paid"}:
        with pytest.raises(FallbackStoppedError) as caught:
            await gateway.generate_text(command)
        error = caught.value
        expected = {
            "limit": FallbackDecision.STOP_ATTEMPT_LIMIT,
            "timeout": FallbackDecision.STOP_UNSAFE_FAILURE,
            "paid": FallbackDecision.STOP_NO_ALTERNATIVES,
        }
        assert error.outcome == expected[scenario]
        assert len(error.attempts) == 1
        assert adapter.calls == (["first"] if scenario == "timeout" else [])
    else:
        result = await gateway.generate_text(command)
        expected_model = "second" if scenario == "fallback" else "first"
        assert result.execution.external_id == expected_model
        assert result.execution.request_id == command.request_id
        assert result.execution.reservation.status == ReservationStatus.FINALIZED
        assert adapter.calls == [expected_model]
        assert len(result.attempts) == (2 if scenario == "fallback" else 1)
        if scenario == "fallback":
            failure = result.attempts[0].failure
            assert failure is not None
            assert failure.phase == ExecutionFailurePhase.BEFORE_RESERVATION
            assert failure.reason == FallbackFailureReason.CANDIDATE_CONFIGURATION
            assert failure.retryable
            assert all(item.request_id == command.request_id for item in result.attempts)
        if scenario == "duplicate":
            with pytest.raises(FallbackStoppedError) as caught:
                await gateway.generate_text(command)
            assert caught.value.outcome == FallbackDecision.STOP_UNSAFE_FAILURE
            failure = caught.value.attempts[0].failure
            assert failure is not None
            assert failure.reason == FallbackFailureReason.DUPLICATE_EXECUTION
            assert adapter.calls == ["first"]
    async with database.session() as session:
        records = (await session.scalars(select(AIUsageReservation))).all()
        if scenario in {"empty", "limit", "paid"}:
            assert not records
        else:
            assert len(records) == 1
            record = records[0]
            assert record.id == command.request_id
            assert record.status == ReservationStatus.FINALIZED.value
            assert record.actual_tokens == (None if scenario == "timeout" else 5)
