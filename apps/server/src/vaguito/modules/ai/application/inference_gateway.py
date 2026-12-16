import asyncio
import math
from uuid import UUID

from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
)
from vaguito.modules.ai.domain.authorized_execution import (
    AuthorizedExecution,
    AuthorizedExecutionRepository,
)
from vaguito.modules.ai.domain.capabilities import CapabilityStatus
from vaguito.modules.ai.domain.economics import (
    EconomicError,
    ExecutionMode,
    ReservationStatus,
    UsageReservation,
)
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionAuthorizationError,
    ExecutionConfigurationError,
    ExecutionProviderError,
    ExecutionReconciliationError,
    ExecutionResponseError,
    ExecutionTimeoutError,
)
from vaguito.modules.ai.domain.inference import (
    CapabilityReader,
    ExecutionTarget,
    ExecutionTargetRepository,
    TextExecutionCommand,
    TextExecutionResult,
    TextGenerationRequest,
    TextGenerationResponse,
    TokenEstimate,
    TokenEstimator,
    build_usage_request,
)
from vaguito.modules.ai.domain.provider_errors import ProviderError


def validate_execution_response(
    value: object,
) -> TextGenerationResponse:
    if not isinstance(value, TextGenerationResponse):
        raise ExecutionResponseError("Invalid text execution response.")

    return value


class InferenceGateway:
    def __init__(
        self,
        *,
        targets: ExecutionTargetRepository,
        capabilities: CapabilityReader,
        execution_repository: AuthorizedExecutionRepository,
        registry: ExecutionRegistry,
        estimator: TokenEstimator,
        timeout_seconds: float,
    ) -> None:
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ExecutionConfigurationError("Execution timeout must be finite and positive.")

        self._targets = targets
        self._capabilities = capabilities
        self._execution_repository = execution_repository
        self._registry = registry
        self._estimator = estimator
        self._timeout_seconds = timeout_seconds

    async def generate_text(
        self,
        command: TextExecutionCommand,
    ) -> TextExecutionResult:
        return await self._execute(
            command,
            ExecutionMode.INFERENCE,
        )

    async def probe_text(
        self,
        command: TextExecutionCommand,
    ) -> TextExecutionResult:
        return await self._execute(
            command,
            ExecutionMode.PROBE,
        )

    async def _authorize(
        self,
        target: ExecutionTarget,
        mode: ExecutionMode,
    ) -> None:
        if mode == ExecutionMode.PROBE:
            return

        if not target.provider.enabled:
            raise ExecutionAuthorizationError("Execution provider is disabled.")

        if not target.model.enabled:
            raise ExecutionAuthorizationError("Execution model is disabled.")

        if not target.model.available:
            raise ExecutionAuthorizationError("Model availability is not confirmed.")

        report = await self._capabilities.report(
            target.provider.slug,
            target.model.external_id,
        )

        if report.model_id != target.model.id:
            raise ExecutionAuthorizationError("Capability report belongs to a different model.")

        verified = any(
            assessment.capability == ModelCapability.TEXT
            and assessment.status == CapabilityStatus.VERIFIED
            for assessment in report.capabilities
        )

        if not verified:
            raise ExecutionAuthorizationError("Text generation capability is not verified.")

    def _validate_estimate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
        estimate: TokenEstimate,
    ) -> None:
        if estimate.output_tokens < request.max_output_tokens:
            raise ExecutionConfigurationError("Token estimate does not cover the output budget.")

        input_limit = target.model.input_token_limit
        output_limit = target.model.output_token_limit

        if input_limit is not None and estimate.input_tokens > input_limit:
            raise ExecutionAuthorizationError("Estimated input exceeds the model token limit.")

        if output_limit is not None and request.max_output_tokens > output_limit:
            raise ExecutionAuthorizationError("Requested output exceeds the model token limit.")

    def _validate_reservation(
        self,
        reservation: UsageReservation,
        execution: AuthorizedExecution,
        status: ReservationStatus,
    ) -> None:
        if (
            reservation.id != execution.request_id
            or reservation.model_id != execution.target.model.id
            or reservation.mode != execution.usage.mode
            or reservation.operation != execution.usage.operation
            or reservation.status != status
            or reservation.reserved_tokens != execution.usage.estimated_tokens
        ):
            raise ExecutionReconciliationError("Economic reservation does not match the execution.")

    async def _cancel_reservation(
        self,
        reservation_id: UUID,
    ) -> None:
        try:
            reservation = await self._execution_repository.cancel(
                reservation_id,
            )

        except Exception:
            raise ExecutionReconciliationError(
                f"Could not cancel reservation {reservation_id}."
            ) from None

        if reservation.id != reservation_id or reservation.status != ReservationStatus.CANCELLED:
            raise ExecutionReconciliationError("Reservation cancellation was not confirmed.")

    async def _finalize_reservation(
        self,
        reservation_id: UUID,
        actual_tokens: int | None,
    ) -> UsageReservation:
        try:
            reservation = await self._execution_repository.finalize(
                reservation_id,
                actual_tokens,
            )

        except Exception:
            raise ExecutionReconciliationError(
                f"Could not finalize reservation {reservation_id}."
            ) from None

        if (
            reservation.id != reservation_id
            or reservation.status != ReservationStatus.FINALIZED
            or reservation.actual_tokens != actual_tokens
        ):
            raise ExecutionReconciliationError("Reservation finalization was not confirmed.")

        return reservation

    async def _execute(
        self,
        command: TextExecutionCommand,
        mode: ExecutionMode,
    ) -> TextExecutionResult:
        target = await self._targets.resolve(
            command.provider_slug,
            command.external_id,
        )

        # Fail immediately if no adapter is registered.
        self._registry.get_text(
            target.provider.adapter,
        )

        await self._authorize(
            target,
            mode,
        )

        estimate = self._estimator.estimate(
            target,
            command.request,
        )

        self._validate_estimate(
            target,
            command.request,
            estimate,
        )

        # Preparation is local and occurs before
        # any economic reservation is created.
        try:
            prepared = self._registry.prepare_text(
                target.provider.adapter,
                target,
                command.request,
            )

        except (
            ExecutionConfigurationError,
            ProviderError,
        ):
            raise

        except Exception:
            raise ExecutionConfigurationError("Text execution preparation failed.") from None

        execution = AuthorizedExecution(
            request_id=command.request_id,
            target=target,
            usage=build_usage_request(
                estimate,
                mode,
            ),
        )

        reservation = await self._execution_repository.reserve_authorized(
            execution,
        )

        self._validate_reservation(
            reservation,
            execution,
            ReservationStatus.RESERVED,
        )

        try:
            dispatched = await self._execution_repository.dispatch_authorized(
                execution,
            )

        except (
            EconomicError,
            ExecutionAuthorizationError,
            ExecutionConfigurationError,
        ):
            await self._cancel_reservation(
                execution.request_id,
            )

            raise

        self._validate_reservation(
            dispatched,
            execution,
            ReservationStatus.DISPATCHED,
        )

        try:
            async with asyncio.timeout(
                self._timeout_seconds,
            ):
                raw_response = await prepared()

            response = validate_execution_response(
                raw_response,
            )

        except (
            TimeoutError,
            ExecutionTimeoutError,
        ):
            await self._finalize_reservation(
                execution.request_id,
                None,
            )

            raise ExecutionTimeoutError("Text execution timed out.") from None

        except asyncio.CancelledError:
            await self._finalize_reservation(
                execution.request_id,
                None,
            )

            raise

        except ExecutionResponseError:
            await self._finalize_reservation(
                execution.request_id,
                None,
            )

            raise ExecutionResponseError("The execution response could not be validated.") from None

        except ProviderError:
            await self._finalize_reservation(
                execution.request_id,
                None,
            )

            raise

        except Exception:
            await self._finalize_reservation(
                execution.request_id,
                None,
            )

            raise ExecutionProviderError("External text execution failed.") from None

        except BaseException:
            await self._finalize_reservation(
                execution.request_id,
                None,
            )

            raise

        actual_tokens = response.usage.total_tokens if response.usage is not None else None

        finalized = await self._finalize_reservation(
            execution.request_id,
            actual_tokens,
        )

        if actual_tokens is None:
            raise ExecutionResponseError("Provider did not report token usage.")

        return TextExecutionResult(
            reservation_id=execution.request_id,
            model_id=target.model.id,
            provider_slug=target.provider.slug,
            external_id=target.model.external_id,
            response=response,
            reservation=finalized,
        )
