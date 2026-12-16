import asyncio
from datetime import UTC, datetime

import pytest
from vaguito.modules.ai.application.fallback_classification import classify_failure
from vaguito.modules.ai.domain.authorized_execution import DuplicateExecutionError
from vaguito.modules.ai.domain.economics import (
    EconomicPolicyDenied,
    QuotaExceeded,
    ReservationConflict,
)
from vaguito.modules.ai.domain.exceptions import CatalogNotFoundError, DomainValidationError
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionAdapterNotRegisteredError,
    ExecutionAuthorizationError,
    ExecutionConfigurationError,
    ExecutionProviderError,
    ExecutionReconciliationError,
    ExecutionResponseError,
    ExecutionTimeoutError,
)
from vaguito.modules.ai.domain.fallback import ExecutionFailurePhase, FallbackFailureReason
from vaguito.modules.ai.domain.provider_errors import (
    CredentialNotFoundError,
    ProviderAuthenticationError,
    ProviderConfigurationError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from vaguito.modules.ai.domain.routed_execution import NoEligibleModelError
from vaguito.modules.ai.domain.routing import RoutingContractError, RoutingDecision


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (QuotaExceeded("test"), FallbackFailureReason.QUOTA_EXCEEDED),
        (ExecutionAuthorizationError("test"), FallbackFailureReason.CANDIDATE_AUTHORIZATION),
        (ExecutionAdapterNotRegisteredError("test"), FallbackFailureReason.CANDIDATE_CONFIGURATION),
        (CredentialNotFoundError("test"), FallbackFailureReason.CANDIDATE_CONFIGURATION),
        (CatalogNotFoundError("test"), FallbackFailureReason.CANDIDATE_NOT_FOUND),
    ],
)
@pytest.mark.parametrize("phase", list(ExecutionFailurePhase))
def test_allowlist_requires_safe_phase(
    error: BaseException, reason: FallbackFailureReason, phase: ExecutionFailurePhase
) -> None:
    failure = classify_failure(error, phase=phase)
    assert failure.reason == reason
    assert failure.phase == phase
    assert failure.retryable == (
        phase
        in {
            ExecutionFailurePhase.BEFORE_RESERVATION,
            ExecutionFailurePhase.RESERVATION_REJECTED,
        }
    )


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (EconomicPolicyDenied("expired"), FallbackFailureReason.ECONOMIC_DENIED),
        (EconomicPolicyDenied("clock rollback"), FallbackFailureReason.ECONOMIC_DENIED),
        (DuplicateExecutionError("test"), FallbackFailureReason.DUPLICATE_EXECUTION),
        (ReservationConflict("test"), FallbackFailureReason.RESERVATION_CONFLICT),
        (ExecutionReconciliationError("test"), FallbackFailureReason.RECONCILIATION_FAILED),
        (ExecutionTimeoutError("test"), FallbackFailureReason.TIMEOUT),
        (ProviderTimeoutError("test"), FallbackFailureReason.TIMEOUT),
        (TimeoutError("test"), FallbackFailureReason.TIMEOUT),
        (asyncio.CancelledError(), FallbackFailureReason.CANCELLED),
        (ExecutionProviderError("test"), FallbackFailureReason.EXTERNAL_FAILURE),
        (ExecutionResponseError("test"), FallbackFailureReason.EXTERNAL_FAILURE),
        (ProviderRateLimitError("test"), FallbackFailureReason.EXTERNAL_FAILURE),
        (ProviderAuthenticationError("test"), FallbackFailureReason.EXTERNAL_FAILURE),
        (ProviderUnavailableError("test"), FallbackFailureReason.EXTERNAL_FAILURE),
        (ProviderConfigurationError("test"), FallbackFailureReason.EXTERNAL_FAILURE),
        (ExecutionConfigurationError("test"), FallbackFailureReason.UNCLASSIFIED),
        (DomainValidationError("test"), FallbackFailureReason.CONTRACT_VIOLATION),
        (RoutingContractError("test"), FallbackFailureReason.CONTRACT_VIOLATION),
        (RuntimeError("test"), FallbackFailureReason.UNCLASSIFIED),
        (KeyboardInterrupt(), FallbackFailureReason.UNCLASSIFIED),
    ],
)
def test_terminal_errors_never_become_retryable(
    error: BaseException, reason: FallbackFailureReason
) -> None:
    for phase in ExecutionFailurePhase:
        failure = classify_failure(error, phase=phase)
        assert failure.reason == reason
        assert not failure.retryable


def test_unknown_phase_is_default() -> None:
    failure = classify_failure(QuotaExceeded("test"))
    assert failure.phase == ExecutionFailurePhase.UNKNOWN
    assert not failure.retryable


def test_no_eligible_model_is_terminal_not_candidate_authorization() -> None:
    error = NoEligibleModelError(RoutingDecision(evaluated_at=datetime.now(UTC), assessments=()))
    failure = classify_failure(error, phase=ExecutionFailurePhase.BEFORE_RESERVATION)
    assert failure.reason == FallbackFailureReason.NO_ELIGIBLE_MODEL
    assert not failure.retryable


def test_unknown_subclass_not_allowlisted() -> None:
    class NewAuthorizationError(ExecutionAuthorizationError):
        pass

    failure = classify_failure(
        NewAuthorizationError("test"), phase=ExecutionFailurePhase.BEFORE_RESERVATION
    )
    assert not failure.retryable


def test_exception_message_is_not_recorded() -> None:
    failure = classify_failure(
        QuotaExceeded("private provider information"),
        phase=ExecutionFailurePhase.RESERVATION_REJECTED,
    )
    assert "private provider information" not in repr(failure)
