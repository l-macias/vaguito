from vaguito.modules.ai.domain.economics import ExecutionMode, ReservationStatus
from vaguito.modules.ai.domain.execution_errors import ExecutionReconciliationError
from vaguito.modules.ai.domain.routed_execution import (
    NoEligibleModelError,
    RoutedTextExecutionCommand,
    RoutedTextExecutionResult,
    SelectedTextExecutor,
)
from vaguito.modules.ai.domain.routing import ModelRouter


class RoutedInferenceGateway:
    """Select once, then delegate to the transactional inference gateway."""

    def __init__(self, *, router: ModelRouter, executor: SelectedTextExecutor) -> None:
        self._router = router
        self._executor = executor

    async def generate_text(self, command: RoutedTextExecutionCommand) -> RoutedTextExecutionResult:
        decision = await self._router.select(command.routing_request)
        selected = decision.selected_assessment
        if selected is None:
            raise NoEligibleModelError(decision)

        result = await self._executor.generate_selected_text(
            request_id=command.request_id,
            request=command.routing_request,
            assessment=selected,
        )
        candidate = selected.candidate
        reservation = result.reservation
        if (
            result.request_id != command.request_id
            or result.model_id != candidate.model_id
            or result.provider_slug != candidate.provider_slug
            or result.external_id != candidate.external_id
            or reservation.id != command.request_id
            or reservation.model_id != candidate.model_id
            or reservation.mode != ExecutionMode.INFERENCE
            or reservation.status != ReservationStatus.FINALIZED
            or selected.estimate is None
            or reservation.reserved_tokens != selected.estimate.total_tokens
            or result.response.usage is None
            or reservation.actual_tokens != result.response.usage.total_tokens
        ):
            raise ExecutionReconciliationError("Routed execution result does not match selection.")
        return RoutedTextExecutionResult(decision=decision, execution=result)
