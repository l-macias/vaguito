from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from vaguito.modules.ai.domain.routing import RoutingCandidate, RoutingContractError


class ExecutionFailurePhase(StrEnum):
    """Trusted observations from the execution gateway, not inferred from error types."""

    BEFORE_RESERVATION = "before_reservation"
    RESERVATION_REJECTED = "reservation_rejected"
    CANCELLED_BEFORE_DISPATCH = "cancelled_before_dispatch"
    DISPATCH_UNCERTAIN = "dispatch_uncertain"
    DISPATCHED = "dispatched"
    FINALIZED = "finalized"
    UNKNOWN = "unknown"


class FallbackFailureReason(StrEnum):
    CANDIDATE_AUTHORIZATION = "candidate_authorization"
    CANDIDATE_CONFIGURATION = "candidate_configuration"
    CANDIDATE_NOT_FOUND = "candidate_not_found"
    QUOTA_EXCEEDED = "quota_exceeded"
    ECONOMIC_DENIED = "economic_denied"
    DUPLICATE_EXECUTION = "duplicate_execution"
    RESERVATION_CONFLICT = "reservation_conflict"
    RECONCILIATION_FAILED = "reconciliation_failed"
    EXTERNAL_FAILURE = "external_failure"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    CONTRACT_VIOLATION = "contract_violation"
    NO_ELIGIBLE_MODEL = "no_eligible_model"
    UNCLASSIFIED = "unclassified"


_RETRYABLE_PHASES = frozenset(
    {ExecutionFailurePhase.BEFORE_RESERVATION, ExecutionFailurePhase.RESERVATION_REJECTED}
)
_RETRYABLE_REASONS = frozenset(
    {
        FallbackFailureReason.CANDIDATE_AUTHORIZATION,
        FallbackFailureReason.CANDIDATE_CONFIGURATION,
        FallbackFailureReason.CANDIDATE_NOT_FOUND,
        FallbackFailureReason.QUOTA_EXCEEDED,
    }
)


def _require_instance(value: object, expected: type[object], message: str) -> None:
    if not isinstance(value, expected):
        raise RoutingContractError(message)


def _validate_count(value: object, *, minimum: int, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise RoutingContractError(f"{name} must be an integer of at least {minimum}.")


@dataclass(frozen=True, slots=True, kw_only=True)
class FallbackFailure:
    phase: ExecutionFailurePhase
    reason: FallbackFailureReason

    def __post_init__(self) -> None:
        _require_instance(self.phase, ExecutionFailurePhase, "Invalid execution failure phase.")
        _require_instance(self.reason, FallbackFailureReason, "Invalid fallback failure reason.")

    @property
    def retryable(self) -> bool:
        # CANCELLED still occupies the execution UUID in the durable ledger.
        # Never allocate another UUID to bypass that constraint.
        return self.phase in _RETRYABLE_PHASES and self.reason in _RETRYABLE_REASONS


@dataclass(frozen=True, slots=True, kw_only=True)
class FallbackAttempt:
    number: int
    request_id: UUID
    candidate: RoutingCandidate
    failure: FallbackFailure | None = None

    def __post_init__(self) -> None:
        _validate_count(self.number, minimum=1, name="Attempt number")
        _require_instance(self.request_id, UUID, "Invalid attempt request identifier.")
        if self.request_id.int == 0:
            raise RoutingContractError("Attempt request identifier cannot be empty.")
        _require_instance(self.candidate, RoutingCandidate, "Invalid attempt candidate.")
        if self.failure is not None:
            _require_instance(self.failure, FallbackFailure, "Invalid attempt failure.")

    @property
    def succeeded(self) -> bool:
        return self.failure is None


class FallbackDecision(StrEnum):
    CONTINUE = "continue"
    STOP_SUCCESS = "stop_success"
    STOP_UNSAFE_FAILURE = "stop_unsafe_failure"
    STOP_ATTEMPT_LIMIT = "stop_attempt_limit"
    STOP_NO_ALTERNATIVES = "stop_no_alternatives"


@dataclass(frozen=True, slots=True, kw_only=True)
class FallbackPolicy:
    """Bound attempts without relaxing the transactional execution restrictions."""

    max_attempts: int

    def __post_init__(self) -> None:
        _validate_count(self.max_attempts, minimum=1, name="Maximum attempts")

    def decide(
        self,
        attempts: tuple[FallbackAttempt, ...],
        *,
        remaining_candidates: int,
    ) -> FallbackDecision:
        _validate_count(remaining_candidates, minimum=0, name="Remaining candidates")
        _require_instance(attempts, tuple, "Attempt history must be immutable.")
        if not attempts or len(attempts) > self.max_attempts:
            raise RoutingContractError("Invalid attempt history length.")

        for attempt in attempts:
            _require_instance(attempt, FallbackAttempt, "Invalid attempt history entry.")

        if any(attempt.number != index for index, attempt in enumerate(attempts, start=1)):
            raise RoutingContractError("Attempt numbers must be consecutive.")
        if any(attempt.request_id != attempts[0].request_id for attempt in attempts):
            raise RoutingContractError("Fallback must preserve the original request identifier.")
        if len({attempt.candidate.route_id for attempt in attempts}) != len(attempts):
            raise RoutingContractError("Fallback cannot repeat a route.")
        if len({attempt.candidate.model_id for attempt in attempts}) != len(attempts):
            raise RoutingContractError("Fallback cannot repeat a model.")
        for attempt in attempts[:-1]:
            if attempt.failure is None or not attempt.failure.retryable:
                raise RoutingContractError("Fallback continued after a terminal attempt.")

        failure = attempts[-1].failure
        if failure is None:
            return FallbackDecision.STOP_SUCCESS
        if not failure.retryable:
            return FallbackDecision.STOP_UNSAFE_FAILURE
        if len(attempts) >= self.max_attempts:
            return FallbackDecision.STOP_ATTEMPT_LIMIT
        if remaining_candidates == 0:
            return FallbackDecision.STOP_NO_ALTERNATIVES
        return FallbackDecision.CONTINUE
