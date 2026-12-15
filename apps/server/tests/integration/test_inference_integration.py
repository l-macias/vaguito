import asyncio
from collections.abc import AsyncGenerator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.catalog_admin import (
    CatalogAdminService,
)
from vaguito.modules.ai.application.economic_governance import (
    EconomicGovernanceService,
)
from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
)
from vaguito.modules.ai.application.inference_gateway import (
    InferenceGateway,
)
from vaguito.modules.ai.domain.authorized_execution import (
    AuthorizedExecution,
    DuplicateExecutionError,
)
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    EconomicPolicyDenied,
    PolicyDecision,
    QuotaLimits,
    ReservationStatus,
    UsageReservation,
)
from vaguito.modules.ai.domain.exceptions import CatalogNotFoundError
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionAuthorizationError,
    ExecutionResponseError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    FinishReason,
    MessageRole,
    TextExecutionCommand,
    TextExecutionResult,
    TextGenerationRequest,
    TextGenerationResponse,
    TextMessage,
    TokenEstimate,
    TokenUsage,
)
from vaguito.modules.ai.infrastructure.composition import (
    build_capability_governance,
    build_catalog_admin,
    build_economic_governance,
)
from vaguito.modules.ai.infrastructure.execution_composition import (
    build_inference_gateway,
)
from vaguito.modules.ai.infrastructure.repositories.authorized_execution import (
    SQLAlchemyAuthorizedExecutionRepository,
)
from vaguito.modules.ai.infrastructure.repositories.execution_targets import (
    SQLAlchemyExecutionTargetRepository,
)
from vaguito.modules.ai.infrastructure.repositories.recovery import (
    SQLAlchemyReservationRecoveryRepository,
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


class CatalogChangingRepository(
    SQLAlchemyAuthorizedExecutionRepository,
):
    def __init__(
        self,
        database: Database,
        admin: CatalogAdminService,
    ) -> None:
        super().__init__(database)

        self._admin = admin

    async def dispatch_authorized(
        self,
        execution: AuthorizedExecution,
    ) -> UsageReservation:
        # Simulate an administrative change immediately
        # before the definitive authorization transaction.
        await self._admin.set_provider_enabled(
            provider_slug=execution.target.provider.slug,
            enabled=False,
        )

        return await super().dispatch_authorized(
            execution,
        )


@dataclass(frozen=True, slots=True)
class InferenceContext:
    database: Database
    gateway: InferenceGateway
    admin: CatalogAdminService
    economics: EconomicGovernanceService
    adapter: SimulatedTextAdapter
    registry: ExecutionRegistry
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
                max_output_tokens=100,
            ),
        )

        yield InferenceContext(
            database=database,
            gateway=gateway,
            admin=admin,
            economics=economics,
            adapter=adapter,
            registry=registry,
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
    assert result.request_id == context.command.request_id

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

    new_command = replace(
        context.command,
        request_id=uuid4(),
    )

    with pytest.raises(EconomicPolicyDenied):
        await context.gateway.probe_text(
            new_command,
        )

    assert context.adapter.calls == 1


async def test_gateway_rejects_persisted_duplicate(
    inference_context: InferenceContext,
) -> None:
    context = inference_context

    await authorize_probe(context)

    original = await context.gateway.probe_text(
        context.command,
    )

    # Build a separate gateway to demonstrate that
    # duplicate protection does not depend on memory.
    second_gateway = build_inference_gateway(
        context.database,
        registry=context.registry,
        estimator=SimulatedEstimator(),
        timeout_seconds=5.0,
    )

    with pytest.raises(DuplicateExecutionError):
        await second_gateway.probe_text(
            context.command,
        )

    assert context.adapter.calls == 1

    recovery = SQLAlchemyReservationRecoveryRepository(
        context.database,
    )

    records = await recovery.list_records(
        PROVIDER,
        None,
        100,
    )

    assert len(records) == 1
    assert records[0].reservation == original.reservation


async def test_concurrent_gateway_requests_execute_once(
    inference_context: InferenceContext,
) -> None:
    context = inference_context

    await authorize_probe(context)

    second_gateway = build_inference_gateway(
        context.database,
        registry=context.registry,
        estimator=SimulatedEstimator(),
        timeout_seconds=5.0,
    )

    results = await asyncio.gather(
        context.gateway.probe_text(
            context.command,
        ),
        second_gateway.probe_text(
            context.command,
        ),
        return_exceptions=True,
    )

    assert sum(isinstance(result, TextExecutionResult) for result in results) == 1

    assert sum(isinstance(result, DuplicateExecutionError) for result in results) == 1

    assert context.adapter.calls == 1

    recovery = SQLAlchemyReservationRecoveryRepository(
        context.database,
    )

    records = await recovery.list_records(
        PROVIDER,
        None,
        100,
    )

    assert len(records) == 1

    assert records[0].reservation.status == ReservationStatus.FINALIZED


async def test_catalog_change_between_reservation_and_dispatch(
    inference_context: InferenceContext,
) -> None:
    context = inference_context

    await authorize_probe(context)

    await context.admin.set_provider_enabled(
        provider_slug=PROVIDER,
        enabled=True,
    )

    gateway = InferenceGateway(
        targets=SQLAlchemyExecutionTargetRepository(
            context.database,
        ),
        capabilities=build_capability_governance(
            context.database,
        ),
        execution_repository=CatalogChangingRepository(
            context.database,
            context.admin,
        ),
        registry=context.registry,
        estimator=SimulatedEstimator(),
        timeout_seconds=5.0,
    )

    with pytest.raises(
        ExecutionAuthorizationError,
        match="revision",
    ):
        await gateway.probe_text(
            context.command,
        )

    assert context.adapter.calls == 0

    recovery = SQLAlchemyReservationRecoveryRepository(
        context.database,
    )

    record = await recovery.get_record(
        PROVIDER,
        context.command.request_id,
    )

    assert record.reservation.status == ReservationStatus.CANCELLED

    assert record.reservation.dispatched_at is None
    assert record.reservation.actual_tokens is None
