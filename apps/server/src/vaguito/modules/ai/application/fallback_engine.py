from uuid import UUID

from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    ExecutionMode,
    ReservationStatus,
)
from vaguito.modules.ai.domain.execution_errors import ExecutionReconciliationError
from vaguito.modules.ai.domain.failure_reporting import (
    ObservedSelectedTextExecutor,
    SelectedExecutionFailure,
)
from vaguito.modules.ai.domain.fallback import (
    FallbackAttempt,
    FallbackDecision,
    FallbackPolicy,
)
from vaguito.modules.ai.domain.fallback_execution import (
    FallbackExecutionResult,
    FallbackStoppedError,
)
from vaguito.modules.ai.domain.inference import TextExecutionResult
from vaguito.modules.ai.domain.routed_execution import (
    NoEligibleModelError,
    RoutedTextExecutionCommand,
)
from vaguito.modules.ai.domain.routing import CandidateAssessment, ModelRouter, RoutingDecision


def _alternatives(decision: RoutingDecision) -> tuple[CandidateAssessment, ...]:
    selected = decision.selected_assessment
    if selected is None:
        return ()
    ordered = [selected]
    seen = {selected.candidate.model_id}
    for item in decision.eligible_assessments:
        if item.candidate.model_id not in seen:
            ordered.append(item)
            seen.add(item.candidate.model_id)
    return tuple(ordered)


def _validate_result(
    request_id: UUID, selected: CandidateAssessment, result: TextExecutionResult
) -> None:
    candidate = selected.candidate
    reservation = result.reservation
    if (
        result.request_id != request_id
        or result.model_id != candidate.model_id
        or result.provider_slug != candidate.provider_slug
        or result.external_id != candidate.external_id
        or reservation.id != request_id
        or reservation.model_id != candidate.model_id
        or reservation.mode != ExecutionMode.INFERENCE
        or reservation.operation != EconomicOperation.GENERATE_CONTENT
        or reservation.status != ReservationStatus.FINALIZED
        or selected.estimate is None
        or reservation.reserved_tokens != selected.estimate.total_tokens
        or result.response.usage is None
        or reservation.actual_tokens != result.response.usage.total_tokens
        or reservation.accounted_tokens < reservation.reserved_tokens
        or reservation.accounted_tokens < result.response.usage.total_tokens
    ):
        raise ExecutionReconciliationError("Fallback execution result does not match selection.")


class FallbackEngine:
    """Try ranked alternatives only on trusted, recoverable pre-reservation failures."""

    def __init__(
        self,
        *,
        router: ModelRouter,
        executor: ObservedSelectedTextExecutor,
        policy: FallbackPolicy,
    ) -> None:
        self._router = router
        self._executor = executor
        self._policy = policy

    async def generate_text(self, command: RoutedTextExecutionCommand) -> FallbackExecutionResult:
        decision = await self._router.select(command.routing_request)
        candidates = _alternatives(decision)
        if not candidates:
            raise NoEligibleModelError(decision)

        attempts: list[FallbackAttempt] = []
        for number, selected in enumerate(candidates, start=1):
            try:
                result = await self._executor.generate_selected_text_observed(
                    request_id=command.request_id,
                    request=command.routing_request,
                    assessment=selected,
                )
            except SelectedExecutionFailure as error:
                if error.request_id != command.request_id or error.candidate != selected.candidate:
                    raise ExecutionReconciliationError(
                        "Observed failure does not match the attempted execution."
                    ) from None
                # A trusted executor must propagate cancellation, not wrap it.
                # Even a malformed cancellation report must never trigger another attempt.
                attempts.append(
                    FallbackAttempt(
                        number=number,
                        request_id=command.request_id,
                        candidate=selected.candidate,
                        failure=error.failure,
                    )
                )
                history = tuple(attempts)
                outcome = self._policy.decide(
                    history, remaining_candidates=len(candidates) - number
                )
                if outcome != FallbackDecision.CONTINUE:
                    raise FallbackStoppedError(
                        decision=decision, attempts=history, outcome=outcome
                    ) from error
                continue

            _validate_result(command.request_id, selected, result)
            attempts.append(
                FallbackAttempt(
                    number=number, request_id=command.request_id, candidate=selected.candidate
                )
            )
            history = tuple(attempts)
            if (
                self._policy.decide(history, remaining_candidates=len(candidates) - number)
                != FallbackDecision.STOP_SUCCESS
            ):
                raise ExecutionReconciliationError("Invalid successful fallback outcome.")
            return FallbackExecutionResult(decision=decision, attempts=history, execution=result)

        raise ExecutionReconciliationError("Fallback ended without a terminal outcome.")
