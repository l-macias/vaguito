from dataclasses import replace
from typing import cast
from uuid import UUID

import pytest
from vaguito.modules.ai.domain.fallback import (
    ExecutionFailurePhase,
    FallbackAttempt,
    FallbackDecision,
    FallbackFailure,
    FallbackFailureReason,
    FallbackPolicy,
)
from vaguito.modules.ai.domain.routing import RoutingCandidate, RoutingContractError

SAFE_FAILURE = FallbackFailure(
    phase=ExecutionFailurePhase.RESERVATION_REJECTED,
    reason=FallbackFailureReason.QUOTA_EXCEEDED,
)


def attempt(number: int = 1) -> FallbackAttempt:
    return FallbackAttempt(
        number=number,
        request_id=UUID(int=100),
        candidate=RoutingCandidate(
            route_id=UUID(int=number),
            provider_id=UUID(int=200),
            model_id=UUID(int=300 + number),
            provider_slug="test-provider",
            external_id=f"model-{number}",
            priority=number,
            catalog_revision=1,
        ),
        failure=SAFE_FAILURE,
    )


@pytest.mark.parametrize("maximum", [0, -1, True, False, 1.5, "3"])
def test_invalid_attempt_limit(maximum: object) -> None:

    with pytest.raises(RoutingContractError):
        FallbackPolicy(max_attempts=cast(int, maximum))


@pytest.mark.parametrize("phase", list(ExecutionFailurePhase))
def test_quota_failure_requires_confirmed_no_reservation(phase: ExecutionFailurePhase) -> None:
    failure = replace(SAFE_FAILURE, phase=phase)
    assert failure.retryable == (
        phase
        in {
            ExecutionFailurePhase.BEFORE_RESERVATION,
            ExecutionFailurePhase.RESERVATION_REJECTED,
        }
    )


def test_continue_with_remaining_candidate() -> None:
    assert (
        FallbackPolicy(max_attempts=2).decide((attempt(),), remaining_candidates=1)
        == FallbackDecision.CONTINUE
    )


def test_attempt_limit_includes_first_attempt() -> None:
    assert (
        FallbackPolicy(max_attempts=2).decide((attempt(), attempt(2)), remaining_candidates=1)
        == FallbackDecision.STOP_ATTEMPT_LIMIT
    )


def test_no_alternatives() -> None:
    assert (
        FallbackPolicy(max_attempts=2).decide((attempt(),), remaining_candidates=0)
        == FallbackDecision.STOP_NO_ALTERNATIVES
    )


def test_success_stops() -> None:
    result = replace(attempt(), failure=None)
    assert result.succeeded
    assert (
        FallbackPolicy(max_attempts=2).decide((result,), remaining_candidates=1)
        == FallbackDecision.STOP_SUCCESS
    )


def test_cancelled_reservation_stops_even_with_alternatives() -> None:
    result = replace(
        attempt(),
        failure=replace(SAFE_FAILURE, phase=ExecutionFailurePhase.CANCELLED_BEFORE_DISPATCH),
    )
    assert (
        FallbackPolicy(max_attempts=2).decide((result,), remaining_candidates=1)
        == FallbackDecision.STOP_UNSAFE_FAILURE
    )


def test_reject_request_identifier_change() -> None:
    second = replace(attempt(2), request_id=UUID(int=101))
    with pytest.raises(RoutingContractError, match="original request identifier"):
        FallbackPolicy(max_attempts=3).decide((attempt(), second), remaining_candidates=1)


def test_reject_repeated_route() -> None:
    second = replace(attempt(2), candidate=attempt().candidate)
    with pytest.raises(RoutingContractError, match="repeat a route"):
        FallbackPolicy(max_attempts=3).decide((attempt(), second), remaining_candidates=1)


def test_reject_repeated_model() -> None:
    second = attempt(2)
    second = replace(
        second, candidate=replace(second.candidate, model_id=attempt().candidate.model_id)
    )
    with pytest.raises(RoutingContractError, match="repeat a model"):
        FallbackPolicy(max_attempts=3).decide((attempt(), second), remaining_candidates=1)


def test_reject_attempt_number_gap() -> None:
    with pytest.raises(RoutingContractError, match="consecutive"):
        FallbackPolicy(max_attempts=3).decide((attempt(), attempt(3)), remaining_candidates=1)


@pytest.mark.parametrize(
    "failure",
    [None, replace(SAFE_FAILURE, phase=ExecutionFailurePhase.DISPATCH_UNCERTAIN)],
)
def test_reject_history_after_terminal_attempt(failure: FallbackFailure | None) -> None:
    with pytest.raises(RoutingContractError, match="terminal attempt"):
        FallbackPolicy(max_attempts=3).decide(
            (replace(attempt(), failure=failure), attempt(2)), remaining_candidates=1
        )


def test_reject_empty_history() -> None:
    with pytest.raises(RoutingContractError, match="history length"):
        FallbackPolicy(max_attempts=2).decide((), remaining_candidates=1)


def test_reject_history_above_limit() -> None:
    with pytest.raises(RoutingContractError, match="history length"):
        FallbackPolicy(max_attempts=1).decide((attempt(), attempt(2)), remaining_candidates=1)


def test_reject_negative_remaining_count() -> None:
    with pytest.raises(RoutingContractError, match="Remaining candidates"):
        FallbackPolicy(max_attempts=2).decide((attempt(),), remaining_candidates=-1)


def test_reject_nil_identifier() -> None:
    with pytest.raises(RoutingContractError, match="cannot be empty"):
        replace(attempt(), request_id=UUID(int=0))
