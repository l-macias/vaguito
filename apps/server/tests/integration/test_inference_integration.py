from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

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
    EconomicPolicyDenied,
    PolicyDecision,
    QuotaLimits,
    ReservationStatus,
)
from vaguito.modules.ai.domain.exceptions import CatalogNotFoundError
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionResponseError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    FinishReason,
    MessageRole,
    TextExecutionCommand,
    TextGenerationRequest,
    TextGenerationResponse,
    TextMessage,
    TokenEstimate,
    TokenUsage,
)
from vaguito.modules.ai.infrastructure.composition import (
    build_catalog_admin,
    build_economic_governance,
)
from vaguito.modules.ai.infrastructure.execution_composition import (
    build_inference_gateway,
)
from vaguito.modules.ai.infrastructure.repositories.execution_targets import (
    SQLAlchemyExecutionTargetRepository,
)

PROVIDER = "test-provider"
MODEL = "models/test-inference"
GROUP = "test-quota"


class SimulatedTextAdapter:
    adapter = "gemini"

    def __init__(self) -> None:
        self.calls = 0
        self.report_usage = True

    async def generate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TextGenerationResponse:
        self.calls += 1

        return TextGenerationResponse(
            text="Simulated response from Vaguito",
            finish_reason=FinishReason.STOP,
            usage=(
                TokenUsage(
                    input_tokens=20,
                    output_tokens=20,
                    total_tokens=40,
                )
                if self.report_usage
                else None
            ),
        )


class SimulatedEstimator:
    def estimate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TokenEstimate:
        return TokenEstimate(
            input_tokens=100,
            output_tokens=request.max_output_tokens,
        )


@dataclass(frozen=True, slots=True)
class InferenceContext:
    database: Database
    gateway: InferenceGateway
    economics: EconomicGovernanceService
    adapter: SimulatedTextAdapter
    command: TextExecutionCommand


@pytest.fixture
async def inference_context(
    migrated_database: None,
) -> AsyncGenerator[InferenceContext, None]:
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
            display_name="Test Provider",
            adapter="gemini",
            credential_ref="VAGUITO_SECRET_TEST",
        )

        await admin.register_model(
            provider_slug=PROVIDER,
            external_id=MODEL,
            display_name="Test Inference Model",
        )

        economics = build_economic_governance(
            database,
        )

        await economics.configure_group(
            provider_slug=PROVIDER,
            group_slug=GROUP,
            limits=QuotaLimits(
                rpm=2,
                tpm=1000,
                rpd=10,
            ),
        )

        adapter = SimulatedTextAdapter()

        registry = ExecutionRegistry()

        registry.register_text(adapter)

        gateway = build_inference_gateway(
            database,
            registry=registry,
            estimator=SimulatedEstimator(),
            timeout_seconds=5.0,
        )

        command = TextExecutionCommand(
            provider_slug=PROVIDER,
            external_id=MODEL,
            request=TextGenerationRequest(
                messages=(
                    TextMessage(
                        role=MessageRole.USER,
                        content="Hello",
                    ),
                ),
                max_output_tokens=100,
            ),
        )

        yield InferenceContext(
            database=database,
            gateway=gateway,
            economics=economics,
            adapter=adapter,
            command=command,
        )

    finally:
        await database.close()


async def authorize_probe(
    context: InferenceContext,
) -> None:
    await context.economics.configure_policy(
        provider_slug=PROVIDER,
        external_id=MODEL,
        group_slug=GROUP,
        operation=EconomicOperation.GENERATE_CONTENT,
        decision=PolicyDecision(
            classification=(EconomicClassification.FREE_CONFIRMED),
            reference="Simulated test authorization",
            expires_at=(datetime.now(UTC) + timedelta(days=1)),
            allow_probe=True,
        ),
    )


async def test_gateway_resolves_persisted_target(
    inference_context: InferenceContext,
) -> None:
    context = inference_context

    repository = SQLAlchemyExecutionTargetRepository(
        context.database,
    )

    target = await repository.resolve(
        PROVIDER,
        MODEL,
    )

    assert target.provider.slug == PROVIDER
    assert target.model.external_id == MODEL

    assert target.model.provider_id == target.provider.id

    assert target.catalog_revision > 0


async def test_missing_target_is_rejected(
    inference_context: InferenceContext,
) -> None:
    repository = SQLAlchemyExecutionTargetRepository(
        inference_context.database,
    )

    with pytest.raises(CatalogNotFoundError):
        await repository.resolve(
            PROVIDER,
            "models/missing",
        )


async def test_gateway_denies_unconfigured_operation(
    inference_context: InferenceContext,
) -> None:
    context = inference_context

    with pytest.raises(EconomicPolicyDenied):
        await context.gateway.probe_text(
            context.command,
        )

    assert context.adapter.calls == 0


async def test_gateway_reconciles_persistent_reservation(
    inference_context: InferenceContext,
) -> None:
    context = inference_context

    await authorize_probe(context)

    result = await context.gateway.probe_text(
        context.command,
    )

    assert context.adapter.calls == 1

    assert result.response.text == "Simulated response from Vaguito"

    assert result.reservation.status == ReservationStatus.FINALIZED

    assert result.reservation.actual_tokens == 40
    assert result.reservation.reserved_tokens == 200
    assert result.reservation.accounted_tokens == 200

    persisted = await context.economics.finalize(
        result.reservation_id,
        40,
    )

    assert persisted == result.reservation


async def test_gateway_blocks_group_on_unknown_usage(
    inference_context: InferenceContext,
) -> None:
    context = inference_context

    await authorize_probe(context)

    context.adapter.report_usage = False

    with pytest.raises(ExecutionResponseError):
        await context.gateway.probe_text(
            context.command,
        )

    groups = await context.economics.list_groups(
        PROVIDER,
    )

    assert len(groups) == 1
    assert groups[0].blocked is True

    with pytest.raises(EconomicPolicyDenied):
        await context.gateway.probe_text(
            context.command,
        )

    assert context.adapter.calls == 1
