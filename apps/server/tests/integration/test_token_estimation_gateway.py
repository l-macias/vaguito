from collections.abc import AsyncGenerator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.economic_governance import (
    EconomicGovernanceService,
)
from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
)
from vaguito.modules.ai.application.inference_gateway import (
    InferenceGateway,
)
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    PolicyDecision,
    QuotaExceeded,
    QuotaLimits,
    ReservationStatus,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    FinishReason,
    MessageRole,
    TextExecutionCommand,
    TextGenerationRequest,
    TextGenerationResponse,
    TextMessage,
    TokenUsage,
)
from vaguito.modules.ai.domain.token_estimation import (
    EstimationProfile,
    EstimationProfileNotFound,
    RequestLimitExceeded,
    RequestLimits,
)
from vaguito.modules.ai.infrastructure.composition import (
    build_catalog_admin,
    build_economic_governance,
)
from vaguito.modules.ai.infrastructure.execution_composition import (
    build_configured_inference_gateway,
)
from vaguito.modules.ai.infrastructure.repositories.recovery import (
    SQLAlchemyReservationRecoveryRepository,
)
from vaguito.modules.ai.infrastructure.token_estimation_settings import (
    TokenEstimationSettings,
)

PROVIDER = "estimation-provider"
MODEL = "models/estimation-example"
GROUP = "estimation-quota"

PROFILE = EstimationProfile(
    provider_slug=PROVIDER,
    adapter="gemini",
    external_id=MODEL,
    request_overhead_tokens=32,
    message_overhead_tokens=16,
    system_overhead_tokens=8,
    safety_factor_percent=125,
    additional_output_tokens=64,
)

LIMITS = RequestLimits(
    max_messages=4,
    max_message_bytes=16,
    max_system_instruction_bytes=16,
    max_total_content_bytes=32,
    max_output_tokens=128,
)


class SimulatedAdapter:
    adapter = "gemini"

    def __init__(self) -> None:
        self.calls = 0

    async def generate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TextGenerationResponse:
        self.calls += 1

        return TextGenerationResponse(
            text="Simulated response",
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(
                input_tokens=10,
                output_tokens=20,
                total_tokens=30,
            ),
        )


@dataclass(frozen=True, slots=True)
class EstimationContext:
    database: Database
    economics: EconomicGovernanceService
    gateway: InferenceGateway
    registry: ExecutionRegistry
    adapter: SimulatedAdapter
    recovery: SQLAlchemyReservationRecoveryRepository
    command: TextExecutionCommand


@pytest.fixture
async def estimation_context(
    migrated_database: None,
) -> AsyncGenerator[EstimationContext, None]:
    database = Database(
        get_settings().database_url,
    )

    try:
        admin = build_catalog_admin(
            database,
            get_settings(),
        )

        await admin.register_provider(
            slug=PROVIDER,
            display_name="Estimation Provider",
            adapter="gemini",
            credential_ref="VAGUITO_SECRET_TEST",
        )

        await admin.register_model(
            provider_slug=PROVIDER,
            external_id=MODEL,
            display_name="Estimation Model",
        )

        economics = build_economic_governance(
            database,
        )

        await economics.configure_group(
            provider_slug=PROVIDER,
            group_slug=GROUP,
            limits=QuotaLimits(
                rpm=5,
                tpm=1000,
                rpd=20,
            ),
        )

        await economics.configure_policy(
            provider_slug=PROVIDER,
            external_id=MODEL,
            group_slug=GROUP,
            operation=EconomicOperation.GENERATE_CONTENT,
            decision=PolicyDecision(
                classification=(EconomicClassification.FREE_CONFIRMED),
                reference="Simulated estimation test policy",
                expires_at=(datetime.now(UTC) + timedelta(days=1)),
                allow_probe=True,
            ),
        )

        adapter = SimulatedAdapter()

        registry = ExecutionRegistry()
        registry.register_text(adapter)

        settings = TokenEstimationSettings(
            ai_token_request_limits=LIMITS,
            ai_token_profiles=(PROFILE,),
        )

        gateway = build_configured_inference_gateway(
            database,
            registry=registry,
            token_settings=settings,
            timeout_seconds=5.0,
        )

        recovery = SQLAlchemyReservationRecoveryRepository(
            database,
        )

        command = TextExecutionCommand(
            request_id=uuid4(),
            provider_slug=PROVIDER,
            external_id=MODEL,
            request=TextGenerationRequest(
                messages=(
                    TextMessage(
                        role=MessageRole.USER,
                        content="Hello",
                    ),
                ),
                max_output_tokens=32,
            ),
        )

        yield EstimationContext(
            database=database,
            economics=economics,
            gateway=gateway,
            registry=registry,
            adapter=adapter,
            recovery=recovery,
            command=command,
        )

    finally:
        await database.close()


async def test_estimated_budget_is_persisted(
    estimation_context: EstimationContext,
) -> None:
    context = estimation_context

    result = await context.gateway.probe_text(
        context.command,
    )

    assert context.adapter.calls == 1
    assert result.reservation.reserved_tokens == 163
    assert result.reservation.accounted_tokens == 163
    assert result.reservation.actual_tokens == 30

    assert result.reservation.status == ReservationStatus.FINALIZED

    record = await context.recovery.get_record(
        PROVIDER,
        context.command.request_id,
    )

    assert record.reservation == result.reservation


async def test_oversized_request_creates_no_reservation(
    estimation_context: EstimationContext,
) -> None:
    context = estimation_context

    request = replace(
        context.command.request,
        messages=(
            TextMessage(
                role=MessageRole.USER,
                content="😀" * 5,
            ),
        ),
    )

    command = replace(
        context.command,
        request=request,
    )

    with pytest.raises(RequestLimitExceeded):
        await context.gateway.probe_text(
            command,
        )

    assert context.adapter.calls == 0

    records = await context.recovery.list_records(
        PROVIDER,
        None,
        100,
    )

    assert records == []


async def test_missing_profile_creates_no_reservation(
    estimation_context: EstimationContext,
) -> None:
    context = estimation_context

    gateway = build_configured_inference_gateway(
        context.database,
        registry=context.registry,
        token_settings=TokenEstimationSettings(
            ai_token_request_limits=LIMITS,
            ai_token_profiles=(),
        ),
        timeout_seconds=5.0,
    )

    with pytest.raises(EstimationProfileNotFound):
        await gateway.probe_text(
            context.command,
        )

    assert context.adapter.calls == 0

    records = await context.recovery.list_records(
        PROVIDER,
        None,
        100,
    )

    assert records == []


async def test_economic_quota_remains_authoritative(
    estimation_context: EstimationContext,
) -> None:
    context = estimation_context

    await context.economics.configure_group(
        provider_slug=PROVIDER,
        group_slug=GROUP,
        limits=QuotaLimits(
            rpm=5,
            tpm=150,
            rpd=20,
        ),
    )

    # The configured estimator calculates 163 tokens,
    # exceeding the quota of 150 tokens per minute.
    with pytest.raises(QuotaExceeded):
        await context.gateway.probe_text(
            context.command,
        )

    assert context.adapter.calls == 0

    records = await context.recovery.list_records(
        PROVIDER,
        None,
        100,
    )

    assert records == []
