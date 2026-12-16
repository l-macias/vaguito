from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from vaguito.modules.ai.domain.capabilities import (
    EvidenceDecision,
    EvidenceKind,
)
from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    ExecutionMode,
    ReservationStatus,
)
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    ExecutionTargetRepository,
    FinishReason,
    MessageRole,
    TextExecutionCommand,
    TextExecutionResult,
    TextGenerationRequest,
    TextMessage,
)
from vaguito.modules.ai.domain.technical_probe import (
    ProbeFailureReason,
    ProbeStatus,
    TechnicalEvidenceRepository,
    TextProbeCommand,
    TextProbeExecutor,
    TextProbeResult,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


def build_probe_challenge(
    command: TextProbeCommand,
) -> str:
    return f"VAGUITO-{command.request_id.hex[:16]}"


def build_probe_request(
    command: TextProbeCommand,
    challenge: str,
) -> TextExecutionCommand:
    return TextExecutionCommand(
        request_id=command.request_id,
        provider_slug=command.provider_slug,
        external_id=command.external_id,
        request=TextGenerationRequest(
            messages=(
                TextMessage(
                    role=MessageRole.USER,
                    content=(
                        "Respond with exactly the following text. "
                        "Do not add explanations, quotes, or formatting.\n"
                        f"{challenge}"
                    ),
                ),
            ),
            max_output_tokens=command.max_output_tokens,
        ),
    )


def evaluate_text_probe(
    *,
    command: TextProbeCommand,
    target: ExecutionTarget,
    challenge: str,
    result: TextExecutionResult,
) -> ProbeFailureReason | None:
    reservation = result.reservation

    if (
        result.request_id != command.request_id
        or result.model_id != target.model.id
        or result.provider_slug != command.provider_slug
        or result.external_id != command.external_id
        or reservation.id != command.request_id
        or reservation.model_id != target.model.id
        or reservation.mode != ExecutionMode.PROBE
        or reservation.operation != EconomicOperation.GENERATE_CONTENT
        or reservation.status != ReservationStatus.FINALIZED
    ):
        return ProbeFailureReason.INVALID_EXECUTION

    usage = result.response.usage

    if usage is None or reservation.actual_tokens is None:
        return ProbeFailureReason.UNKNOWN_USAGE

    if (
        usage.total_tokens != reservation.actual_tokens
        or reservation.actual_tokens <= 0
        or reservation.accounted_tokens < reservation.actual_tokens
    ):
        return ProbeFailureReason.INVALID_EXECUTION

    if reservation.actual_tokens > reservation.reserved_tokens:
        return ProbeFailureReason.BUDGET_OVERRUN

    if result.response.finish_reason != FinishReason.STOP:
        return ProbeFailureReason.INCOMPLETE_RESPONSE

    if result.response.text.strip() != challenge:
        return ProbeFailureReason.UNEXPECTED_TEXT

    return None


class TechnicalVerificationService:
    def __init__(
        self,
        *,
        targets: ExecutionTargetRepository,
        executor: TextProbeExecutor,
        evidence: TechnicalEvidenceRepository,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._targets = targets
        self._executor = executor
        self._evidence = evidence
        self._clock = clock

    async def verify_text(
        self,
        command: TextProbeCommand,
    ) -> TextProbeResult:
        target = await self._targets.resolve(
            command.provider_slug,
            command.external_id,
        )

        if (
            target.provider.slug != command.provider_slug
            or target.model.external_id != command.external_id
        ):
            raise ExecutionConfigurationError("Probe target does not match its request.")

        challenge = build_probe_challenge(
            command,
        )

        execution = await self._executor.probe_text(
            build_probe_request(
                command,
                challenge,
            ),
        )

        failure = evaluate_text_probe(
            command=command,
            target=target,
            challenge=challenge,
            result=execution,
        )

        reservation = execution.reservation

        if failure is not None:
            return TextProbeResult(
                request_id=command.request_id,
                provider_slug=command.provider_slug,
                external_id=command.external_id,
                status=ProbeStatus.FAILED,
                reserved_tokens=reservation.reserved_tokens,
                actual_tokens=reservation.actual_tokens,
                failure_reason=failure,
            )

        now = self._clock()

        if now.tzinfo is None or now.utcoffset() is None:
            raise ExecutionConfigurationError("Probe clock must return an aware datetime.")

        now = now.astimezone(UTC)

        decision = EvidenceDecision(
            capability=ModelCapability.TEXT,
            kind=EvidenceKind.TECHNICAL_PROBE,
            reference=(f"text-probe:v1;reservation={command.request_id};challenge=exact-match"),
            recorded_at=now,
            observed_at=now,
            expires_at=(
                now
                + timedelta(
                    seconds=command.evidence_ttl_seconds,
                )
            ),
        )

        evidence = await self._evidence.record_verified_text(
            target=target,
            reservation_id=command.request_id,
            decision=decision,
        )

        return TextProbeResult(
            request_id=command.request_id,
            provider_slug=command.provider_slug,
            external_id=command.external_id,
            status=ProbeStatus.VERIFIED,
            reserved_tokens=reservation.reserved_tokens,
            actual_tokens=reservation.actual_tokens,
            evidence=evidence,
        )
