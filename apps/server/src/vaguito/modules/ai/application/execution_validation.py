from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
    PreparedTextExecution,
)
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionAuthorizationError,
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    TextGenerationRequest,
    TokenEstimate,
)
from vaguito.modules.ai.domain.provider_errors import ProviderError


class ModelInputLimitExceeded(ExecutionAuthorizationError):
    """The estimated input is larger than the model input limit."""


class ModelOutputLimitExceeded(ExecutionAuthorizationError):
    """The requested output is larger than the model output limit."""


def validate_execution_estimate(
    target: ExecutionTarget,
    request: TextGenerationRequest,
    estimate: TokenEstimate,
) -> None:
    """Shared estimate validation for routing and execution."""
    if estimate.output_tokens < request.max_output_tokens:
        raise ExecutionConfigurationError("Token estimate does not cover the output budget.")

    input_limit = target.model.input_token_limit
    output_limit = target.model.output_token_limit

    if input_limit is not None and estimate.input_tokens > input_limit:
        raise ModelInputLimitExceeded("Estimated input exceeds the model token limit.")

    if output_limit is not None and request.max_output_tokens > output_limit:
        raise ModelOutputLimitExceeded("Requested output exceeds the model token limit.")


def prepare_text_execution(
    registry: ExecutionRegistry,
    target: ExecutionTarget,
    request: TextGenerationRequest,
) -> PreparedTextExecution:
    """Prepare a local execution, sanitizing unexpected preparation errors."""
    try:
        return registry.prepare_text(target.provider.adapter, target, request)
    except (ExecutionConfigurationError, ProviderError):
        raise
    except Exception:
        raise ExecutionConfigurationError("Text execution preparation failed.") from None
