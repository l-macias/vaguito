from dataclasses import dataclass, field

from vaguito.modules.ai.domain.execution_errors import ExecutionError
from vaguito.modules.ai.domain.fallback import FallbackAttempt, FallbackDecision
from vaguito.modules.ai.domain.inference import TextExecutionResult
from vaguito.modules.ai.domain.routing import RoutingDecision


@dataclass(frozen=True, slots=True, kw_only=True)
class FallbackExecutionResult:
    """Initial routing decision and the actual successful execution."""

    decision: RoutingDecision
    attempts: tuple[FallbackAttempt, ...]
    execution: TextExecutionResult = field(repr=False)


class FallbackStoppedError(ExecutionError):
    """An observed failure stopped fallback; history contains no request content."""

    def __init__(
        self,
        *,
        decision: RoutingDecision,
        attempts: tuple[FallbackAttempt, ...],
        outcome: FallbackDecision,
    ) -> None:
        super().__init__(f"Model fallback stopped: {outcome.value}.")
        self.decision = decision
        self.attempts = attempts
        self.outcome = outcome
