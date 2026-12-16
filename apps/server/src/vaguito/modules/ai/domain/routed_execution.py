from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.execution_errors import ExecutionAuthorizationError
from vaguito.modules.ai.domain.inference import TextExecutionResult
from vaguito.modules.ai.domain.routing import (
    CandidateAssessment,
    RoutingContractError,
    RoutingDecision,
    RoutingRequest,
)


class NoEligibleModelError(ExecutionAuthorizationError):
    def __init__(self, decision: RoutingDecision) -> None:
        super().__init__("No eligible model exists for the requested route purpose.")
        self.decision = decision


def _require_instance(value: object, expected: type[object]) -> None:
    if not isinstance(value, expected):
        raise RoutingContractError("Invalid routed execution command.")


@dataclass(frozen=True, slots=True, kw_only=True)
class RoutedTextExecutionCommand:
    request_id: UUID
    routing_request: RoutingRequest = field(repr=False)

    def __post_init__(self) -> None:
        _require_instance(self.request_id, UUID)
        _require_instance(self.routing_request, RoutingRequest)
        if self.request_id.int == 0:
            raise RoutingContractError("Execution identifier cannot be empty.")


@dataclass(frozen=True, slots=True, kw_only=True)
class RoutedTextExecutionResult:
    decision: RoutingDecision
    execution: TextExecutionResult = field(repr=False)


class SelectedTextExecutor(Protocol):
    async def generate_selected_text(
        self,
        *,
        request_id: UUID,
        request: RoutingRequest,
        assessment: CandidateAssessment,
    ) -> TextExecutionResult: ...
