from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.execution_errors import ExecutionError
from vaguito.modules.ai.domain.fallback import FallbackFailure
from vaguito.modules.ai.domain.inference import TextExecutionResult
from vaguito.modules.ai.domain.routing import CandidateAssessment, RoutingCandidate, RoutingRequest


class SelectedExecutionFailure(ExecutionError):
    """A sanitized failure with phase observed by the trusted execution gateway."""

    def __init__(
        self, *, request_id: UUID, candidate: RoutingCandidate, failure: FallbackFailure
    ) -> None:
        super().__init__(
            f"Selected execution failed: {failure.phase.value}/{failure.reason.value}."
        )
        self.request_id = request_id
        self.candidate = candidate
        self.failure = failure


class ObservedSelectedTextExecutor(Protocol):
    async def generate_selected_text_observed(
        self,
        *,
        request_id: UUID,
        request: RoutingRequest,
        assessment: CandidateAssessment,
    ) -> TextExecutionResult: ...
