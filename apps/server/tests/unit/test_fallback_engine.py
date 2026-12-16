import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from vaguito.modules.ai.application.fallback_engine import FallbackEngine
from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    ExecutionMode,
    ReservationStatus,
    UsageReservation,
)
from vaguito.modules.ai.domain.enums import RoutePurpose
from vaguito.modules.ai.domain.execution_errors import ExecutionReconciliationError
from vaguito.modules.ai.domain.failure_reporting import SelectedExecutionFailure
from vaguito.modules.ai.domain.fallback import (
    ExecutionFailurePhase,
    FallbackDecision,
    FallbackFailure,
    FallbackFailureReason,
    FallbackPolicy,
)
from vaguito.modules.ai.domain.fallback_execution import FallbackStoppedError
from vaguito.modules.ai.domain.inference import (
    FinishReason,
    MessageRole,
    TextExecutionResult,
    TextGenerationRequest,
    TextGenerationResponse,
    TextMessage,
    TokenEstimate,
    TokenUsage,
)
from vaguito.modules.ai.domain.routed_execution import (
    NoEligibleModelError,
    RoutedTextExecutionCommand,
)
from vaguito.modules.ai.domain.routing import (
    CandidateAssessment,
    RoutingCandidate,
    RoutingDecision,
    RoutingRejectionReason,
    RoutingRequest,
)

NOW = datetime(2026, 12, 16, tzinfo=UTC)
RECOVERABLE = FallbackFailure(
    phase=ExecutionFailurePhase.RESERVATION_REJECTED,
    reason=FallbackFailureReason.QUOTA_EXCEEDED,
)


def command() -> RoutedTextExecutionCommand:
    return RoutedTextExecutionCommand(
        request_id=uuid4(),
        routing_request=RoutingRequest(
            purpose=RoutePurpose.CONVERSATION,
            request=TextGenerationRequest(
                messages=(TextMessage(role=MessageRole.USER, content="test"),),
                max_output_tokens=10,
            ),
        ),
    )


def candidate(priority: int) -> CandidateAssessment:
    return CandidateAssessment(
        candidate=RoutingCandidate(
            route_id=uuid4(),
            provider_id=uuid4(),
            model_id=uuid4(),
            provider_slug="test",
            external_id=str(priority),
            priority=priority,
            catalog_revision=0,
        ),
        estimate=TokenEstimate(input_tokens=10, output_tokens=10),
    )


class Router:
    def __init__(self, items: tuple[CandidateAssessment, ...]) -> None:
        self.calls = 0
        selected = next((item for item in items if item.eligible), None)
        self.decision = RoutingDecision(
            evaluated_at=NOW,
            assessments=items,
            selected_route_id=selected.candidate.route_id if selected is not None else None,
        )

    async def select(self, request: RoutingRequest) -> RoutingDecision:
        self.calls += 1
        return self.decision


class Executor:
    def __init__(
        self,
        outcomes: tuple[FallbackFailure | BaseException | None, ...],
        *,
        mismatch: bool = False,
        corrupt_result: bool = False,
    ) -> None:
        self.outcomes = outcomes
        self.mismatch = mismatch
        self.corrupt_result = corrupt_result
        self.calls: list[tuple[UUID, RoutingRequest, CandidateAssessment]] = []

    async def generate_selected_text_observed(
        self, *, request_id: UUID, request: RoutingRequest, assessment: CandidateAssessment
    ) -> TextExecutionResult:
        outcome = self.outcomes[len(self.calls)]
        self.calls.append((request_id, request, assessment))
        if isinstance(outcome, BaseException):
            raise outcome
        item = assessment.candidate
        if outcome is not None:
            raise SelectedExecutionFailure(
                request_id=uuid4() if self.mismatch else request_id,
                candidate=item,
                failure=outcome,
            )
        estimate = assessment.estimate
        assert estimate is not None
        return TextExecutionResult(
            reservation_id=uuid4() if self.corrupt_result else request_id,
            model_id=item.model_id,
            provider_slug=item.provider_slug,
            external_id=item.external_id,
            response=TextGenerationResponse(
                text="ok", finish_reason=FinishReason.STOP, usage=TokenUsage(total_tokens=5)
            ),
            reservation=UsageReservation(
                id=request_id,
                model_id=item.model_id,
                group_id=uuid4(),
                policy_id=uuid4(),
                policy_revision=0,
                group_revision=0,
                mode=ExecutionMode.INFERENCE,
                operation=EconomicOperation.GENERATE_CONTENT,
                status=ReservationStatus.FINALIZED,
                reserved_tokens=estimate.total_tokens,
                accounted_tokens=estimate.total_tokens,
                actual_tokens=5,
                created_at=NOW,
                accounted_at=NOW,
                dispatched_at=NOW,
                finalized_at=NOW,
            ),
        )


async def test_fallback_preserves_uuid_and_order() -> None:
    first, second = candidate(0), candidate(1)
    router = Router((first, second))
    executor = Executor((RECOVERABLE, None))
    cmd = command()
    engine = FallbackEngine(router=router, executor=executor, policy=FallbackPolicy(max_attempts=2))
    result = await engine.generate_text(cmd)
    assert result.decision is router.decision
    assert result.execution.model_id == second.candidate.model_id
    assert [a.failure for a in result.attempts] == [RECOVERABLE, None]
    assert executor.calls == [
        (cmd.request_id, cmd.routing_request, item) for item in (first, second)
    ]
    assert router.calls == 1


async def test_first_success_stops() -> None:
    router = Router((candidate(0), candidate(1)))
    executor = Executor((None,))
    result = await FallbackEngine(
        router=router, executor=executor, policy=FallbackPolicy(max_attempts=2)
    ).generate_text(command())
    assert len(result.attempts) == len(executor.calls) == 1


@pytest.mark.parametrize(
    "phase",
    [
        ExecutionFailurePhase.CANCELLED_BEFORE_DISPATCH,
        ExecutionFailurePhase.DISPATCH_UNCERTAIN,
        ExecutionFailurePhase.DISPATCHED,
        ExecutionFailurePhase.FINALIZED,
        ExecutionFailurePhase.UNKNOWN,
    ],
)
async def test_unsafe_phase_stops(phase: ExecutionFailurePhase) -> None:
    executor = Executor((replace(RECOVERABLE, phase=phase),))
    engine = FallbackEngine(
        router=Router((candidate(0), candidate(1))),
        executor=executor,
        policy=FallbackPolicy(max_attempts=2),
    )
    with pytest.raises(FallbackStoppedError) as error:
        await engine.generate_text(command())
    assert error.value.outcome == FallbackDecision.STOP_UNSAFE_FAILURE
    assert len(executor.calls) == 1


@pytest.mark.parametrize(
    "limit,count,outcome",
    [
        (1, 3, FallbackDecision.STOP_ATTEMPT_LIMIT),
        (3, 2, FallbackDecision.STOP_NO_ALTERNATIVES),
    ],
)
async def test_exhaustion(limit: int, count: int, outcome: FallbackDecision) -> None:
    executor = Executor((RECOVERABLE,) * count)
    engine = FallbackEngine(
        router=Router(tuple(candidate(i) for i in range(count))),
        executor=executor,
        policy=FallbackPolicy(max_attempts=limit),
    )
    with pytest.raises(FallbackStoppedError) as error:
        await engine.generate_text(command())
    assert error.value.outcome == outcome
    assert len(executor.calls) == min(limit, count)
    assert len(error.value.attempts) == len(executor.calls)


async def test_skips_rejected_and_duplicate_model() -> None:
    first, second, third = candidate(0), candidate(1), candidate(2)
    duplicate = replace(
        second, candidate=replace(second.candidate, model_id=first.candidate.model_id)
    )
    rejected = replace(candidate(3), rejection_reasons=(RoutingRejectionReason.MODEL_DISABLED,))
    executor = Executor((RECOVERABLE, None))
    engine = FallbackEngine(
        router=Router((first, duplicate, rejected, third)),
        executor=executor,
        policy=FallbackPolicy(max_attempts=4),
    )
    result = await engine.generate_text(command())
    assert [a.candidate for a in result.attempts] == [first.candidate, third.candidate]


async def test_empty_selection() -> None:
    executor = Executor(())
    engine = FallbackEngine(
        router=Router(()), executor=executor, policy=FallbackPolicy(max_attempts=2)
    )
    with pytest.raises(NoEligibleModelError):
        await engine.generate_text(command())
    assert not executor.calls


@pytest.mark.parametrize("error", [RuntimeError("unknown"), asyncio.CancelledError()])
async def test_unobserved_error_propagates(error: BaseException) -> None:
    executor = Executor((error,))
    engine = FallbackEngine(
        router=Router((candidate(0), candidate(1))),
        executor=executor,
        policy=FallbackPolicy(max_attempts=2),
    )
    with pytest.raises(type(error)):
        await engine.generate_text(command())
    assert len(executor.calls) == 1


@pytest.mark.parametrize("mismatch", [True, False])
async def test_inconsistent_executor_stops(mismatch: bool) -> None:
    executor = Executor(
        (RECOVERABLE if mismatch else None,), mismatch=mismatch, corrupt_result=not mismatch
    )
    engine = FallbackEngine(
        router=Router((candidate(0), candidate(1))),
        executor=executor,
        policy=FallbackPolicy(max_attempts=2),
    )
    with pytest.raises(ExecutionReconciliationError):
        await engine.generate_text(command())
    assert len(executor.calls) == 1
