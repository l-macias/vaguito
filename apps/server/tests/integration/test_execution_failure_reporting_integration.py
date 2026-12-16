from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.capability_governance import CapabilityGovernanceService
from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
    PreparedTextExecution,
)
from vaguito.modules.ai.application.inference_gateway import InferenceGateway
from vaguito.modules.ai.domain.authorized_execution import AuthorizedExecution
from vaguito.modules.ai.domain.capabilities import EvidenceDecision, EvidenceKind
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    PolicyDecision,
    QuotaLimits,
    ReservationStatus,
    UsageReservation,
)
from vaguito.modules.ai.domain.enums import ModelCapability, RoutePurpose
from vaguito.modules.ai.domain.failure_reporting import SelectedExecutionFailure
from vaguito.modules.ai.domain.fallback import ExecutionFailurePhase, FallbackFailureReason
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
from vaguito.modules.ai.domain.routing import CandidateAssessment, RoutingRequest
from vaguito.modules.ai.infrastructure.models import AIModel, AIProvider, AIRoute
from vaguito.modules.ai.infrastructure.models.economics import AIUsageReservation
from vaguito.modules.ai.infrastructure.repositories.authorized_execution import (
    SQLAlchemyAuthorizedExecutionRepository,
)
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    SQLAlchemyCapabilityRepository,
)
from vaguito.modules.ai.infrastructure.repositories.economics import SQLAlchemyEconomicRepository
from vaguito.modules.ai.infrastructure.repositories.execution_targets import (
    SQLAlchemyExecutionTargetRepository,
)
from vaguito.modules.ai.infrastructure.repositories.routing_candidates import (
    SQLAlchemyRoutingCandidateSource,
)

NOW = datetime(2026, 12, 16, tzinfo=UTC)


@pytest.fixture
async def failure_database(migrated_database: None) -> AsyncIterator[Database]:
    database = Database(get_settings().database_url)
    try:
        yield database
    finally:
        await database.close()


class Estimator:
    def estimate(self, target: ExecutionTarget, request: TextGenerationRequest) -> TokenEstimate:
        return TokenEstimate(input_tokens=10, output_tokens=request.max_output_tokens)


class Adapter:
    adapter = "test"

    def __init__(self, *, fail: bool) -> None:
        self.calls = 0
        self.fail = fail

    async def generate(
        self, target: ExecutionTarget, request: TextGenerationRequest
    ) -> TextGenerationResponse:
        self.calls += 1
        if self.fail:
            raise TimeoutError("private provider detail")
        return TextGenerationResponse(
            text="ok", finish_reason=FinishReason.STOP, usage=TokenUsage(total_tokens=5)
        )

    def prepare(
        self, target: ExecutionTarget, request: TextGenerationRequest
    ) -> PreparedTextExecution:
        async def execute() -> TextGenerationResponse:
            return await self.generate(target, request)

        return execute


class DispatchRouteChangeRepository(SQLAlchemyAuthorizedExecutionRepository):
    def __init__(self, database: Database) -> None:
        super().__init__(database, clock=lambda: NOW)
        self.database = database

    async def dispatch_authorized(self, execution: AuthorizedExecution) -> UsageReservation:
        async with self.database.session() as session:
            await session.execute(update(AIRoute).values(enabled=False))
            await session.commit()
        return await super().dispatch_authorized(execution)


class UncertainReservationRepository(SQLAlchemyAuthorizedExecutionRepository):
    async def reserve_authorized(self, execution: AuthorizedExecution) -> UsageReservation:
        await super().reserve_authorized(execution)
        raise RuntimeError("simulated lost commit acknowledgement")


async def seed(database: Database, *, tpm: int) -> tuple[RoutingRequest, CandidateAssessment]:
    async with database.session() as session:
        provider = AIProvider(slug="test", display_name="Test", adapter="test", enabled=True)
        session.add(provider)
        await session.flush()
        model = AIModel(
            provider_id=provider.id,
            external_id="free",
            display_name="Free",
            enabled=True,
            available=True,
            supported_operations=["generateContent"],
        )
        session.add(model)
        await session.flush()
        session.add(AIRoute(purpose="conversation", model_id=model.id, priority=0, enabled=True))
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
    await economics.configure_group("test", "shared", QuotaLimits(rpm=10, tpm=tpm, rpd=10), False)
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
    request = RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=TextGenerationRequest(
            messages=(TextMessage(role=MessageRole.USER, content="test"),),
            max_output_tokens=10,
        ),
    )
    candidates = await SQLAlchemyRoutingCandidateSource(database, max_candidates=10).discover(
        request
    )
    return request, CandidateAssessment(
        candidate=candidates[0],
        estimate=TokenEstimate(
            input_tokens=10,
            output_tokens=10,
        ),
    )


@pytest.mark.parametrize(
    "scenario", ["preflight", "quota", "cancelled", "uncertain", "timeout", "success"]
)
async def test_observed_execution_phases(failure_database: Database, scenario: str) -> None:
    database = failure_database
    request, assessment = await seed(database, tpm=10 if scenario == "quota" else 1000)
    registry = ExecutionRegistry(require_preflight=True)
    adapter = Adapter(fail=scenario == "timeout")
    if scenario != "preflight":
        registry.register_text(adapter, prepare=adapter.prepare)
    repo: SQLAlchemyAuthorizedExecutionRepository
    if scenario == "cancelled":
        repo = DispatchRouteChangeRepository(database)
    elif scenario == "uncertain":
        repo = UncertainReservationRepository(database, clock=lambda: NOW)
    else:
        repo = SQLAlchemyAuthorizedExecutionRepository(database, clock=lambda: NOW)
    gateway = InferenceGateway(
        targets=SQLAlchemyExecutionTargetRepository(database),
        capabilities=CapabilityGovernanceService(
            SQLAlchemyCapabilityRepository(database), clock=lambda: NOW
        ),
        execution_repository=repo,
        registry=registry,
        estimator=Estimator(),
        timeout_seconds=5,
    )
    request_id = uuid4()
    if scenario == "success":
        result = await gateway.generate_selected_text_observed(
            request_id=request_id,
            request=request,
            assessment=assessment,
        )
        assert result.reservation.status == ReservationStatus.FINALIZED
        assert adapter.calls == 1
        return
    expected = {
        "preflight": (ExecutionFailurePhase.BEFORE_RESERVATION, None, False),
        "quota": (ExecutionFailurePhase.RESERVATION_REJECTED, None, True),
        "cancelled": (
            ExecutionFailurePhase.CANCELLED_BEFORE_DISPATCH,
            ReservationStatus.CANCELLED,
            False,
        ),
        "uncertain": (ExecutionFailurePhase.UNKNOWN, ReservationStatus.RESERVED, False),
        "timeout": (ExecutionFailurePhase.FINALIZED, ReservationStatus.FINALIZED, False),
    }
    phase, status, retryable = expected[scenario]
    with pytest.raises(SelectedExecutionFailure) as caught:
        await gateway.generate_selected_text_observed(
            request_id=request_id,
            request=request,
            assessment=assessment,
        )
    error = caught.value
    assert error.request_id == request_id
    assert error.candidate == assessment.candidate
    assert error.failure.phase == phase
    assert error.failure.retryable == retryable
    if scenario == "quota":
        assert error.failure.reason == FallbackFailureReason.QUOTA_EXCEEDED
    assert "private provider detail" not in str(error)
    assert adapter.calls == (1 if scenario == "timeout" else 0)
    async with database.session() as session:
        record = await session.scalar(
            select(AIUsageReservation).where(AIUsageReservation.id == request_id)
        )
        if status is None:
            assert record is None
        else:
            assert record is not None
            assert record.status == status.value
