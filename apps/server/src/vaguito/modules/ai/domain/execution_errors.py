from vaguito.modules.ai.domain.exceptions import AIDomainError


class ExecutionError(AIDomainError):
    """Base error for AI execution."""


class ExecutionConfigurationError(ExecutionError):
    """Invalid execution configuration."""


class ExecutionAdapterNotRegisteredError(ExecutionError):
    """No execution adapter supports the requested provider."""


class ExecutionAuthorizationError(ExecutionError):
    """The requested execution is not technically authorized."""


class ExecutionTimeoutError(ExecutionError):
    """The execution exceeded its configured timeout."""


class ExecutionResponseError(ExecutionError):
    """The provider returned an invalid execution response."""


class ExecutionProviderError(ExecutionError):
    """The external execution failed."""


class ExecutionReconciliationError(ExecutionError):
    """The execution outcome could not be persisted safely."""
