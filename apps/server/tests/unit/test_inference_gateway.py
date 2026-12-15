import asyncio
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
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
from vaguito.modules.ai.domain.capabilities import (
    CapabilityAssessment,
    CapabilityReport,
    CapabilityStatus,
)
from vaguito.modules.ai.domain.economics import (
    EconomicPolicyDenied,
    ExecutionMode,
    QuotaExceeded,
    ReservationConflict,
    ReservationStatus,
    UsageReservation,
)
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionAdapterNotRegisteredError,
    ExecutionAuthorizationError,
    ExecutionConfigurationError,
    ExecutionProviderError,
    ExecutionReconciliationError,
    ExecutionResponseError,
    ExecutionTimeoutError,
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

NOW = datetime(
    2026,
    12,
    15,
    12,
    tzinfo=UTC,
)


class FakeTargets:
    def __init__(
        self,
        target: ExecutionTarget,
        events: list[str],
    ) -> None:
        self.target = target
        self.events = events

    async def resolve(
        self,
        provider_slug: str,
        external_id: str,
    ) -> ExecutionTarget:
        self.events.append("resolve")

        return self.target


class FakeCapabilities:
    def __init__(
        self,
        model_id: UUID,
        events: list[str],
    ) -> None:
        self.model_id = model_id
        self.events = events
        self.status = CapabilityStatus.VERIFIED

    async def report(
        self,
        provider_slug: str,
        external_id: str,
    ) -> CapabilityReport:
        self.events.append("authorize")

        return CapabilityReport(
            model_id=self.model_id,
            external_id=external_id,
            evaluated_at=NOW,
            catalog_hints=("text",),
            supported_operations=("generateContent",),
            capabilities=(
                CapabilityAssessment(
                    capability=ModelCapability.TEXT,
                    status=self.status,
                ),
            ),
        )


class FakeEstimator:
    def __init__(
        self,
        events: list[str],
    ) -> None:
        self.events = events

        self.result = TokenEstimate(
            input_tokens=50,
            output_tokens=100,
        )

    def estimate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TokenEstimate:
        self.events.append("estimate")

        return self.result


class FakeAuthorizedExecutionRepository:
    def __init__(
        self,
        events: list[str],
    ) -> None:
        self.events = events

        self.reservations: dict[
            UUID,
            UsageReservation,
        ] = {}

        self.executions: dict[
            UUID,
            AuthorizedExecution,
        ] = {}

        self.reserve_error: Exception | None = None
        self.dispatch_error: Exception | None = None
        self.finalize_error: Exception | None = None
        self.cancel_error: Exception | None = None

    def _current(
        self,
        reservation_id: UUID,
    ) -> UsageReservation:
        return self.reservations[reservation_id]

    async def reserve_authorized(
        self,
        execution: AuthorizedExecution,
    ) -> UsageReservation:
        self.events.append("reserve_authorized")

        if self.reserve_error is not None:
            raise self.reserve_error

        request_id = execution.request_id

        if request_id in self.reservations:
            raise DuplicateExecutionError("Execution identifier has already been used.")

        request = execution.usage

        reservation = UsageReservation(
            id=request_id,
            model_id=execution.target.model.id,
            group_id=uuid4(),
            policy_id=uuid4(),
            policy_revision=1,
            group_revision=1,
            mode=request.mode,
            operation=request.operation,
            status=ReservationStatus.RESERVED,
            reserved_tokens=request.estimated_tokens,
            accounted_tokens=request.estimated_tokens,
            actual_tokens=None,
            created_at=NOW,
            accounted_at=NOW,
            dispatched_at=None,
            finalized_at=None,
        )

        self.reservations[request_id] = reservation
        self.executions[request_id] = execution

        return reservation

    async def dispatch_authorized(
        self,
        execution: AuthorizedExecution,
    ) -> UsageReservation:
        self.events.append("dispatch_authorized")

        if self.dispatch_error is not None:
            raise self.dispatch_error

        request_id = execution.request_id

        if self.executions[request_id] != execution:
            raise ReservationConflict("Execution changed.")

        current = self._current(
            request_id,
        )

        if current.status != ReservationStatus.RESERVED:
            raise ReservationConflict("Invalid dispatch state.")

        reservation = replace(
            current,
            status=ReservationStatus.DISPATCHED,
            dispatched_at=NOW,
        )

        self.reservations[request_id] = reservation

        return reservation

    async def finalize(
        self,
        reservation_id: UUID,
        actual_tokens: int | None,
    ) -> UsageReservation:
        self.events.append(
            f"finalize:{actual_tokens}",
        )

        if self.finalize_error is not None:
            raise self.finalize_error

        current = self._current(
            reservation_id,
        )

        if current.status != ReservationStatus.DISPATCHED:
            raise ReservationConflict("Invalid finalization state.")

        reservation = replace(
            current,
            status=ReservationStatus.FINALIZED,
            actual_tokens=actual_tokens,
            accounted_tokens=max(
                current.reserved_tokens,
                actual_tokens or 0,
            ),
            finalized_at=NOW,
        )

        self.reservations[reservation_id] = reservation

        return reservation

    async def cancel(
        self,
        reservation_id: UUID,
    ) -> UsageReservation:
        self.events.append("cancel")

        if self.cancel_error is not None:
            raise self.cancel_error

        current = self._current(
            reservation_id,
        )

        if current.status != ReservationStatus.RESERVED:
            raise ReservationConflict("Invalid cancellation state.")

        reservation = replace(
            current,
            status=ReservationStatus.CANCELLED,
            finalized_at=NOW,
        )

        self.reservations[reservation_id] = reservation

        return reservation


class FakeAdapter:
    adapter = "test"

    def __init__(
        self,
        events: list[str],
    ) -> None:
        self.events = events
        self.failure: BaseException | None = None
        self.wait_for_cancellation = False

        self.entered = asyncio.Event()

        self.response = TextGenerationResponse(
            text="Hello from Vaguito",
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(
                input_tokens=20,
                output_tokens=30,
                total_tokens=50,
            ),
        )

    async def generate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TextGenerationResponse:
        self.events.append("generate")

        self.entered.set()

        if self.wait_for_cancellation:
            await asyncio.Event().wait()

        if self.failure is not None:
            raise self.failure

        return self.response


@dataclass(frozen=True, slots=True)
class GatewayContext:
    gateway: InferenceGateway
    command: TextExecutionCommand
    targets: FakeTargets
    capabilities: FakeCapabilities
    repository: FakeAuthorizedExecutionRepository
    estimator: FakeEstimator
    adapter: FakeAdapter
    registry: ExecutionRegistry
    events: list[str]


def build_context(
    timeout_seconds: float = 5.0,
) -> GatewayContext:
    events: list[str] = []

    provider = Provider(
        slug="test-provider",
        display_name="Test Provider",
        adapter="test",
        enabled=True,
    )

    model = Model(
        provider_id=provider.id,
        external_id="models/example",
        display_name="Example Model",
        enabled=True,
        available=True,
        input_token_limit=1000,
        output_token_limit=1000,
    )

    target = ExecutionTarget(
        provider=provider,
        model=model,
        catalog_revision=1,
    )

    targets = FakeTargets(
        target,
        events,
    )

    capabilities = FakeCapabilities(
        model.id,
        events,
    )

    repository = FakeAuthorizedExecutionRepository(
        events,
    )

    estimator = FakeEstimator(events)
    adapter = FakeAdapter(events)

    registry = ExecutionRegistry()
    registry.register_text(adapter)

    gateway = InferenceGateway(
        targets=targets,
        capabilities=capabilities,
        execution_repository=repository,
        registry=registry,
        estimator=estimator,
        timeout_seconds=timeout_seconds,
    )

    command = TextExecutionCommand(
        request_id=uuid4(),
        provider_slug=provider.slug,
        external_id=model.external_id,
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

    return GatewayContext(
        gateway=gateway,
        command=command,
        targets=targets,
        capabilities=capabilities,
        repository=repository,
        estimator=estimator,
        adapter=adapter,
        registry=registry,
        events=events,
    )


async def test_successful_execution_order() -> None:
    context = build_context()

    result = await context.gateway.generate_text(
        context.command,
    )

    assert context.events == [
        "resolve",
        "authorize",
        "estimate",
        "reserve_authorized",
        "dispatch_authorized",
        "generate",
        "finalize:50",
    ]

    assert result.response.text == "Hello from Vaguito"

    assert result.reservation.status == ReservationStatus.FINALIZED

    assert result.reservation.actual_tokens == 50
    assert result.reservation.reserved_tokens == 150
    assert result.reservation_id == result.reservation.id
    assert result.request_id == context.command.request_id


@pytest.mark.parametrize(
    "field",
    ["provider", "model", "availability"],
)
async def test_disabled_target_blocks_inference(
    field: str,
) -> None:
    context = build_context()

    target = context.targets.target

    if field == "provider":
        target = replace(
            target,
            provider=replace(
                target.provider,
                enabled=False,
            ),
        )

    elif field == "model":
        target = replace(
            target,
            model=replace(
                target.model,
                enabled=False,
            ),
        )

    else:
        target = replace(
            target,
            model=replace(
                target.model,
                available=False,
            ),
        )

    context.targets.target = target

    with pytest.raises(ExecutionAuthorizationError):
        await context.gateway.generate_text(
            context.command,
        )

    assert "reserve_authorized" not in context.events
    assert "generate" not in context.events


@pytest.mark.parametrize(
    "status",
    [
        CapabilityStatus.UNVERIFIED,
        CapabilityStatus.ATTESTED,
        CapabilityStatus.EXPIRED,
        CapabilityStatus.REVOKED,
    ],
)
async def test_unverified_capability_blocks_inference(
    status: CapabilityStatus,
) -> None:
    context = build_context()

    context.capabilities.status = status

    with pytest.raises(ExecutionAuthorizationError):
        await context.gateway.generate_text(
            context.command,
        )

    assert "reserve_authorized" not in context.events
    assert "generate" not in context.events


async def test_probe_uses_independent_economic_mode() -> None:
    context = build_context()

    target = context.targets.target

    context.targets.target = replace(
        target,
        provider=replace(
            target.provider,
            enabled=False,
        ),
        model=replace(
            target.model,
            enabled=False,
            available=False,
        ),
    )

    context.capabilities.status = CapabilityStatus.UNVERIFIED

    result = await context.gateway.probe_text(
        context.command,
    )

    assert result.reservation.mode == ExecutionMode.PROBE

    assert "authorize" not in context.events
    assert "reserve_authorized" in context.events
    assert "generate" in context.events


async def test_economic_denial_blocks_probe() -> None:
    context = build_context()

    context.repository.reserve_error = EconomicPolicyDenied(
        "Probe is not authorized.",
    )

    with pytest.raises(EconomicPolicyDenied):
        await context.gateway.probe_text(
            context.command,
        )

    assert "generate" not in context.events
    assert "cancel" not in context.events


async def test_missing_adapter_prevents_reservation() -> None:
    context = build_context()

    target = context.targets.target

    context.targets.target = replace(
        target,
        provider=replace(
            target.provider,
            adapter="missing",
        ),
    )

    with pytest.raises(
        ExecutionAdapterNotRegisteredError,
    ):
        await context.gateway.generate_text(
            context.command,
        )

    assert "reserve_authorized" not in context.events


async def test_estimate_must_cover_output_budget() -> None:
    context = build_context()

    context.estimator.result = TokenEstimate(
        input_tokens=50,
        output_tokens=99,
    )

    with pytest.raises(
        ExecutionConfigurationError,
    ):
        await context.gateway.generate_text(
            context.command,
        )

    assert "reserve_authorized" not in context.events


async def test_input_limit_is_enforced() -> None:
    context = build_context()

    context.estimator.result = TokenEstimate(
        input_tokens=1001,
        output_tokens=100,
    )

    with pytest.raises(ExecutionAuthorizationError):
        await context.gateway.generate_text(
            context.command,
        )

    assert "reserve_authorized" not in context.events


async def test_output_limit_is_enforced() -> None:
    context = build_context()

    target = context.targets.target

    context.targets.target = replace(
        target,
        model=replace(
            target.model,
            output_token_limit=99,
        ),
    )

    with pytest.raises(ExecutionAuthorizationError):
        await context.gateway.generate_text(
            context.command,
        )

    assert "reserve_authorized" not in context.events


async def test_quota_exhaustion_blocks_execution() -> None:
    context = build_context()

    context.repository.reserve_error = QuotaExceeded(
        "Quota exhausted.",
    )

    with pytest.raises(QuotaExceeded):
        await context.gateway.generate_text(
            context.command,
        )

    assert "generate" not in context.events
    assert "dispatch_authorized" not in context.events


@pytest.mark.parametrize(
    "reason",
    [
        "Catalog revision changed.",
        "Text capability is no longer verified.",
    ],
)
async def test_atomic_authorization_rejection_cancels(
    reason: str,
) -> None:
    context = build_context()

    context.repository.dispatch_error = ExecutionAuthorizationError(reason)

    with pytest.raises(ExecutionAuthorizationError):
        await context.gateway.generate_text(
            context.command,
        )

    assert context.events[-1] == "cancel"
    assert "generate" not in context.events

    reservation = context.repository.reservations[context.command.request_id]

    assert reservation.status == ReservationStatus.CANCELLED


async def test_economic_dispatch_rejection_cancels() -> None:
    context = build_context()

    context.repository.dispatch_error = EconomicPolicyDenied(
        "Dispatch rejected.",
    )

    with pytest.raises(EconomicPolicyDenied):
        await context.gateway.generate_text(
            context.command,
        )

    assert "generate" not in context.events
    assert context.events[-1] == "cancel"


async def test_uncertain_dispatch_failure_is_not_cancelled() -> None:
    context = build_context()

    context.repository.dispatch_error = RuntimeError(
        "Unknown commit outcome.",
    )

    with pytest.raises(RuntimeError):
        await context.gateway.generate_text(
            context.command,
        )

    assert "generate" not in context.events
    assert "cancel" not in context.events
    assert context.events[-1] == "dispatch_authorized"


async def test_cancellation_failure_prevents_execution() -> None:
    context = build_context()

    context.repository.dispatch_error = ExecutionAuthorizationError(
        "Authorization revoked.",
    )

    context.repository.cancel_error = RuntimeError(
        "Private database error.",
    )

    with pytest.raises(
        ExecutionReconciliationError,
    ) as exc:
        await context.gateway.generate_text(
            context.command,
        )

    assert "generate" not in context.events
    assert "Private database error" not in str(exc.value)


async def test_duplicate_request_does_not_execute_again() -> None:
    context = build_context()

    original = await context.gateway.generate_text(
        context.command,
    )

    with pytest.raises(DuplicateExecutionError):
        await context.gateway.generate_text(
            context.command,
        )

    assert context.events.count("generate") == 1
    assert context.events.count("finalize:50") == 1
    assert "cancel" not in context.events

    assert context.repository.reservations[context.command.request_id] == original.reservation


async def test_duplicate_does_not_cancel_inflight_execution() -> None:
    context = build_context()

    context.adapter.wait_for_cancellation = True

    task = asyncio.create_task(
        context.gateway.generate_text(
            context.command,
        )
    )

    try:
        await asyncio.wait_for(
            context.adapter.entered.wait(),
            timeout=1.0,
        )

        with pytest.raises(DuplicateExecutionError):
            await context.gateway.generate_text(
                context.command,
            )

        assert "cancel" not in context.events
        assert context.events.count("generate") == 1

        reservation = context.repository.reservations[context.command.request_id]

        assert reservation.status == ReservationStatus.DISPATCHED

    finally:
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task

    assert context.events[-1] == "finalize:None"


async def test_provider_failure_is_reconciled() -> None:
    context = build_context()

    context.adapter.failure = RuntimeError(
        "private-provider-error",
    )

    with pytest.raises(
        ExecutionProviderError,
    ) as exc:
        await context.gateway.generate_text(
            context.command,
        )

    assert context.events[-1] == "finalize:None"
    assert "private-provider-error" not in str(exc.value)


async def test_timeout_is_reconciled() -> None:
    context = build_context(
        timeout_seconds=0.01,
    )

    context.adapter.wait_for_cancellation = True

    with pytest.raises(ExecutionTimeoutError):
        await context.gateway.generate_text(
            context.command,
        )

    assert context.events[-1] == "finalize:None"


async def test_cancelled_execution_is_reconciled() -> None:
    context = build_context()

    context.adapter.wait_for_cancellation = True

    task = asyncio.create_task(
        context.gateway.generate_text(
            context.command,
        )
    )

    try:
        await asyncio.wait_for(
            context.adapter.entered.wait(),
            timeout=1.0,
        )

    finally:
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task

    assert context.events[-1] == "finalize:None"


async def test_missing_usage_is_not_assumed_zero() -> None:
    context = build_context()

    context.adapter.response = replace(
        context.adapter.response,
        usage=None,
    )

    with pytest.raises(ExecutionResponseError):
        await context.gateway.generate_text(
            context.command,
        )

    assert context.events[-1] == "finalize:None"


async def test_reconciliation_failure_blocks_result() -> None:
    context = build_context()

    context.repository.finalize_error = RuntimeError(
        "private-database-error",
    )

    with pytest.raises(
        ExecutionReconciliationError,
    ) as exc:
        await context.gateway.generate_text(
            context.command,
        )

    assert "private-database-error" not in str(exc.value)
    assert context.events[-1] == "finalize:50"


@pytest.mark.parametrize(
    "timeout",
    [0.0, -1.0, float("inf"), float("nan")],
)
def test_invalid_timeout_is_rejected(
    timeout: float,
) -> None:
    with pytest.raises(
        ExecutionConfigurationError,
    ):
        build_context(timeout_seconds=timeout)
