import asyncio
import math
from dataclasses import dataclass
from uuid import UUID

from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
)
from vaguito.modules.ai.application.execution_validation import (
    prepare_text_execution,
    validate_execution_estimate,
)
from vaguito.modules.ai.application.fallback_classification import classify_failure
from vaguito.modules.ai.domain.authorized_execution import (
    AuthorizedExecution,
    AuthorizedExecutionRepository,
)
from vaguito.modules.ai.domain.capabilities import CapabilityStatus
from vaguito.modules.ai.domain.economics import (
    EconomicError,
    ExecutionMode,
    QuotaExceeded,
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
from vaguito.modules.ai.domain.failure_reporting import SelectedExecutionFailure
from vaguito.modules.ai.domain.fallback import ExecutionFailurePhase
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
from vaguito.modules.ai.domain.routing import CandidateAssessment, RoutingRequest
from vaguito.modules.ai.domain.routing_authorization import RoutingAuthorization


def validate_execution_response(
    value: object,
) -> TextGenerationResponse:
    if not isinstance(value, TextGenerationResponse):
        raise ExecutionResponseError("Invalid text execution response.")

    return value


@dataclass(slots=True)
class _FailureObservation:
    phase: ExecutionFailurePhase = ExecutionFailurePhase.BEFORE_RESERVATION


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

    async def generate_selected_text(
        self,
        *,
        request_id: UUID,
        request: RoutingRequest,
        assessment: CandidateAssessment,
    ) -> TextExecutionResult:
        return await self._generate_selected_text(
            request_id=request_id, request=request, assessment=assessment
        )

    async def generate_selected_text_observed(
        self,
        *,
        request_id: UUID,
        request: RoutingRequest,
        assessment: CandidateAssessment,
    ) -> TextExecutionResult:
        """Report failures for fallback callers; never consume task cancellation."""
        observation = _FailureObservation()
        try:
            return await self._generate_selected_text(
                request_id=request_id,
                request=request,
                assessment=assessment,
                observation=observation,
            )
        except Exception as error:
            raise SelectedExecutionFailure(
                request_id=request_id,
                candidate=assessment.candidate,
                failure=classify_failure(error, phase=observation.phase),
            ) from error

    async def _generate_selected_text(
        self,
        *,
        request_id: UUID,
        request: RoutingRequest,
        assessment: CandidateAssessment,
        observation: _FailureObservation | None = None,
    ) -> TextExecutionResult:
        routing = RoutingAuthorization.from_assessment(request, assessment)
        return await self._execute(
            TextExecutionCommand(
                request_id=request_id,
                provider_slug=routing.candidate.provider_slug,
                external_id=routing.candidate.external_id,
                request=request.request,
            ),
            ExecutionMode.INFERENCE,
            routing=routing,
            observation=observation,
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
        validate_execution_estimate(target, request, estimate)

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
        *,
        routing: RoutingAuthorization | None = None,
        observation: _FailureObservation | None = None,
    ) -> TextExecutionResult:
        state = observation if observation is not None else _FailureObservation()
        target = await self._targets.resolve(
            command.provider_slug,
            command.external_id,
        )

        if routing is not None:
            routing.validate_target(target)
            if not self._registry.has_text_preflight(target.provider.adapter):
                raise ExecutionConfigurationError("Routed execution requires explicit preflight.")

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

        if routing is not None:
            routing.validate_estimate(estimate)

        # Preparation is local and occurs before
        # any economic reservation is created.
        prepared = prepare_text_execution(
            self._registry,
            target,
            command.request,
        )

        execution = AuthorizedExecution(
            request_id=command.request_id,
            target=target,
            routing=routing,
            usage=build_usage_request(
                estimate,
                mode,
            ),
        )

        # A failed or interrupted commit must not be interpreted as a rollback.
        state.phase = ExecutionFailurePhase.UNKNOWN
        try:
            reservation = await self._execution_repository.reserve_authorized(execution)
        except (QuotaExceeded, ExecutionAuthorizationError):
            # Repository contract: these rejections escape only after rollback.
            state.phase = ExecutionFailurePhase.RESERVATION_REJECTED
            raise

        self._validate_reservation(
            reservation,
            execution,
            ReservationStatus.RESERVED,
        )

        state.phase = ExecutionFailurePhase.DISPATCH_UNCERTAIN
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
            state.phase = ExecutionFailurePhase.CANCELLED_BEFORE_DISPATCH

            raise

        self._validate_reservation(
            dispatched,
            execution,
            ReservationStatus.DISPATCHED,
        )

        state.phase = ExecutionFailurePhase.DISPATCHED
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
            state.phase = ExecutionFailurePhase.FINALIZED

            raise ExecutionTimeoutError("Text execution timed out.") from None

        except asyncio.CancelledError:
            await self._finalize_reservation(
                execution.request_id,
                None,
            )
            state.phase = ExecutionFailurePhase.FINALIZED

            raise

        except ExecutionResponseError:
            await self._finalize_reservation(
                execution.request_id,
                None,
            )
            state.phase = ExecutionFailurePhase.FINALIZED

            raise ExecutionResponseError("The execution response could not be validated.") from None

        except ProviderError:
            await self._finalize_reservation(
                execution.request_id,
                None,
            )
            state.phase = ExecutionFailurePhase.FINALIZED

            raise

        except Exception:
            await self._finalize_reservation(
                execution.request_id,
                None,
            )
            state.phase = ExecutionFailurePhase.FINALIZED

            raise ExecutionProviderError("External text execution failed.") from None

        except BaseException:
            await self._finalize_reservation(
                execution.request_id,
                None,
            )
            state.phase = ExecutionFailurePhase.FINALIZED

            raise

        actual_tokens = response.usage.total_tokens if response.usage is not None else None

        finalized = await self._finalize_reservation(
            execution.request_id,
            actual_tokens,
        )

        state.phase = ExecutionFailurePhase.FINALIZED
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
