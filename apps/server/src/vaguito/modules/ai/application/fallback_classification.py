import asyncio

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
    ExecutionProviderError,
    ExecutionReconciliationError,
    ExecutionResponseError,
    ExecutionTimeoutError,
)
from vaguito.modules.ai.domain.fallback import (
    ExecutionFailurePhase,
    FallbackFailure,
    FallbackFailureReason,
)
from vaguito.modules.ai.domain.provider_errors import (
    CredentialNotFoundError,
    ProviderError,
    ProviderTimeoutError,
)
from vaguito.modules.ai.domain.routed_execution import NoEligibleModelError
from vaguito.modules.ai.domain.routing import RoutingContractError


def _classify_reason(error: BaseException) -> FallbackFailureReason:
    # Terminal categories take precedence over the narrow recoverable allowlist.
    if isinstance(error, asyncio.CancelledError):
        return FallbackFailureReason.CANCELLED
    if isinstance(error, DuplicateExecutionError):
        return FallbackFailureReason.DUPLICATE_EXECUTION
    if isinstance(error, ExecutionReconciliationError):
        return FallbackFailureReason.RECONCILIATION_FAILED
    if isinstance(error, ReservationConflict):
        return FallbackFailureReason.RESERVATION_CONFLICT
    if isinstance(error, NoEligibleModelError):
        return FallbackFailureReason.NO_ELIGIBLE_MODEL
    if isinstance(error, (RoutingContractError, DomainValidationError)):
        return FallbackFailureReason.CONTRACT_VIOLATION
    if isinstance(error, (TimeoutError, ExecutionTimeoutError, ProviderTimeoutError)):
        return FallbackFailureReason.TIMEOUT
    if isinstance(error, EconomicPolicyDenied):
        # Also represents global coordination failures or clock rollback.
        # Do not infer candidate-local denial from exception message text.
        return FallbackFailureReason.ECONOMIC_DENIED

    # Exact types: an unknown subclass is not an automatic permission to retry.
    error_type = type(error)
    if error_type is QuotaExceeded:
        return FallbackFailureReason.QUOTA_EXCEEDED
    if error_type is ExecutionAuthorizationError:
        return FallbackFailureReason.CANDIDATE_AUTHORIZATION
    if error_type in (ExecutionAdapterNotRegisteredError, CredentialNotFoundError):
        return FallbackFailureReason.CANDIDATE_CONFIGURATION
    if error_type is CatalogNotFoundError:
        return FallbackFailureReason.CANDIDATE_NOT_FOUND
    if isinstance(error, (ProviderError, ExecutionProviderError, ExecutionResponseError)):
        return FallbackFailureReason.EXTERNAL_FAILURE
    return FallbackFailureReason.UNCLASSIFIED


def classify_failure(
    error: BaseException,
    *,
    phase: ExecutionFailurePhase = ExecutionFailurePhase.UNKNOWN,
) -> FallbackFailure:
    """Classify an observed failure without interpreting messages or authorizing retries.

    BEFORE_RESERVATION means no reservation was attempted for this candidate.
    RESERVATION_REJECTED requires confirmed rollback, not a guessed commit outcome.
    A retry must reuse the logical request UUID and pass all gateway checks again.
    The caller must propagate cancellation rather than consume it as a normal result.
    """
    return FallbackFailure(phase=phase, reason=_classify_reason(error))
