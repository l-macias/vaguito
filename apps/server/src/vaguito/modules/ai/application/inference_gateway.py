import asyncio
import math
from uuid import UUID

from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
)
from vaguito.modules.ai.domain.capabilities import CapabilityStatus
from vaguito.modules.ai.domain.economics import (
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
    EconomicExecutionPort,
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
        economics: EconomicExecutionPort,
        registry: ExecutionRegistry,
        estimator: TokenEstimator,
        timeout_seconds: float,
    ) -> None:
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ExecutionConfigurationError("Execution timeout must be finite and positive.")

        self._targets = targets
        self._capabilities = capabilities
        self._economics = economics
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
        target: ExecutionTarget,
        estimate: TokenEstimate,
        mode: ExecutionMode,
        status: ReservationStatus,
    ) -> None:
        expected = build_usage_request(
            estimate,
            mode,
        )

        if (
            reservation.model_id != target.model.id
            or reservation.mode != mode
            or reservation.operation != expected.operation
            or reservation.status != status
            or reservation.reserved_tokens < expected.estimated_tokens
        ):
            raise ExecutionReconciliationError("Economic reservation does not match the execution.")

    async def _cancel_reservation(
        self,
        reservation_id: UUID,
    ) -> None:
        try:
            reservation = await self._economics.cancel(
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
            reservation = await self._economics.finalize(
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

        adapter = self._registry.get_text(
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

        reservation = await self._economics.reserve(
            provider_slug=command.provider_slug,
            external_id=command.external_id,
            request=build_usage_request(
                estimate,
                mode,
            ),
        )

        # All failures before dispatch can safely release
        # the reservation because no adapter has been invoked.
        try:
            self._validate_reservation(
                reservation,
                target,
                estimate,
                mode,
                ReservationStatus.RESERVED,
            )

            current = await self._targets.resolve(
                command.provider_slug,
                command.external_id,
            )

            if current != target:
                raise ExecutionAuthorizationError("Execution target changed after reservation.")

            await self._authorize(
                current,
                mode,
            )

        except BaseException:
            await self._cancel_reservation(
                reservation.id,
            )

            raise

        # If dispatch itself fails, its commit outcome may
        # be uncertain. Leave recovery to the usage ledger.
        dispatched = await self._economics.dispatch(
            reservation.id,
        )

        if dispatched.id != reservation.id:
            raise ExecutionReconciliationError("Dispatch returned an unexpected reservation.")

        self._validate_reservation(
            dispatched,
            target,
            estimate,
            mode,
            ReservationStatus.DISPATCHED,
        )

        try:
            async with asyncio.timeout(
                self._timeout_seconds,
            ):
                raw_response = await adapter.generate(
                    target,
                    command.request,
                )

            response = validate_execution_response(
                raw_response,
            )

        except TimeoutError:
            await self._finalize_reservation(
                reservation.id,
                None,
            )

            raise ExecutionTimeoutError("Text execution timed out.") from None

        except asyncio.CancelledError:
            await self._finalize_reservation(
                reservation.id,
                None,
            )

            raise

        except ExecutionResponseError:
            await self._finalize_reservation(
                reservation.id,
                None,
            )

            raise ExecutionResponseError("The execution response could not be validated.") from None

        except Exception:
            await self._finalize_reservation(
                reservation.id,
                None,
            )

            raise ExecutionProviderError("External text execution failed.") from None

        except BaseException:
            await self._finalize_reservation(
                reservation.id,
                None,
            )

            raise

        actual_tokens = response.usage.total_tokens if response.usage is not None else None

        finalized = await self._finalize_reservation(
            reservation.id,
            actual_tokens,
        )

        if actual_tokens is None:
            raise ExecutionResponseError("Provider did not report token usage.")

        return TextExecutionResult(
            reservation_id=reservation.id,
            model_id=target.model.id,
            provider_slug=target.provider.slug,
            external_id=target.model.external_id,
            response=response,
            reservation=finalized,
        )
