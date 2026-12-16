from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from vaguito.modules.ai.application.technical_verification import (
    TechnicalVerificationService,
    build_probe_challenge,
    build_probe_request,
)
from vaguito.modules.ai.domain.capabilities import (
    CapabilityEvidence,
    EvidenceDecision,
    EvidenceKind,
)
from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    ExecutionMode,
    ReservationStatus,
    UsageReservation,
)
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionTimeoutError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    FinishReason,
    TextExecutionCommand,
    TextExecutionResult,
    TextGenerationResponse,
    TokenUsage,
)
from vaguito.modules.ai.domain.technical_probe import (
    ProbeFailureReason,
    ProbeStatus,
    TechnicalEvidenceConflict,
    TextProbeCommand,
)

NOW = datetime(
    2026,
    12,
    16,
    12,
    tzinfo=UTC,
)

PROVIDER = "probe-provider"
MODEL = "models/probe-example"


def example_command() -> TextProbeCommand:
    return TextProbeCommand(
        request_id=uuid4(),
        provider_slug=PROVIDER,
        external_id=MODEL,
        max_output_tokens=64,
        evidence_ttl_seconds=3600,
    )


def example_target() -> ExecutionTarget:
    provider = Provider(
        slug=PROVIDER,
        display_name="Probe Provider",
        adapter="test",
    )

    model = Model(
        provider_id=provider.id,
        external_id=MODEL,
        display_name="Probe Model",
    )

    return ExecutionTarget(
        provider=provider,
        model=model,
        catalog_revision=4,
    )


class FakeTargets:
    def __init__(
        self,
        target: ExecutionTarget,
    ) -> None:
        self.target = target

    async def resolve(
        self,
        provider_slug: str,
        external_id: str,
    ) -> ExecutionTarget:
        return self.target


class FakeExecutor:
    def __init__(
        self,
        command: TextProbeCommand,
        target: ExecutionTarget,
    ) -> None:
        self.calls: list[TextExecutionCommand] = []
        self.error: Exception | None = None

        reservation = UsageReservation(
            id=command.request_id,
            model_id=target.model.id,
            group_id=uuid4(),
            policy_id=uuid4(),
            policy_revision=1,
            group_revision=1,
            mode=ExecutionMode.PROBE,
            operation=EconomicOperation.GENERATE_CONTENT,
            status=ReservationStatus.FINALIZED,
            reserved_tokens=200,
            accounted_tokens=200,
            actual_tokens=60,
            created_at=NOW,
            accounted_at=NOW,
            dispatched_at=NOW,
            finalized_at=NOW,
        )

        self.result = TextExecutionResult(
            reservation_id=command.request_id,
            model_id=target.model.id,
            provider_slug=command.provider_slug,
            external_id=command.external_id,
            response=TextGenerationResponse(
                text=build_probe_challenge(command),
                finish_reason=FinishReason.STOP,
                usage=TokenUsage(total_tokens=60),
            ),
            reservation=reservation,
        )

    async def probe_text(
        self,
        command: TextExecutionCommand,
    ) -> TextExecutionResult:
        self.calls.append(command)

        if self.error is not None:
            raise self.error

        return self.result


class FakeEvidenceRepository:
    def __init__(self) -> None:
        self.calls: list[EvidenceDecision] = []
        self.error: Exception | None = None
        self.reservation_ids: list[UUID] = []

    async def record_verified_text(
        self,
        *,
        target: ExecutionTarget,
        reservation_id: UUID,
        decision: EvidenceDecision,
    ) -> CapabilityEvidence:
        self.calls.append(decision)
        self.reservation_ids.append(reservation_id)

        if self.error is not None:
            raise self.error

        return CapabilityEvidence(
            id=uuid4(),
            model_id=target.model.id,
            revision=target.catalog_revision + 1,
            decision=decision,
        )


def build_service(
    command: TextProbeCommand,
) -> tuple[
    TechnicalVerificationService,
    FakeExecutor,
    FakeEvidenceRepository,
]:
    target = example_target()

    executor = FakeExecutor(
        command,
        target,
    )

    repository = FakeEvidenceRepository()

    service = TechnicalVerificationService(
        targets=FakeTargets(target),
        executor=executor,
        evidence=repository,
        clock=lambda: NOW,
    )

    return service, executor, repository


def test_probe_challenge_is_deterministic() -> None:
    command = example_command()

    assert build_probe_challenge(command) == f"VAGUITO-{command.request_id.hex[:16]}"


def test_distinct_requests_have_distinct_challenges() -> None:
    first = replace(
        example_command(),
        request_id=UUID(
            "12345678-1234-4321-8000-000000000001",
        ),
    )

    second = replace(
        first,
        request_id=UUID(
            "87654321-4321-4321-8000-000000000001",
        ),
    )

    assert build_probe_challenge(first) != build_probe_challenge(second)


def test_probe_request_preserves_identity() -> None:
    command = example_command()
    challenge = build_probe_challenge(command)

    request = build_probe_request(
        command,
        challenge,
    )

    assert request.request_id == command.request_id
    assert request.provider_slug == command.provider_slug
    assert request.external_id == command.external_id
    assert request.request.max_output_tokens == 64
    assert challenge in request.request.messages[0].content


def test_nil_request_id_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_command(),
            request_id=UUID(int=0),
        )


@pytest.mark.parametrize(
    "ttl",
    [0, -1],
)
def test_invalid_evidence_ttl_is_rejected(
    ttl: int,
) -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_command(),
            evidence_ttl_seconds=ttl,
        )


def test_invalid_output_budget_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_command(),
            max_output_tokens=0,
        )


async def test_successful_probe_records_evidence() -> None:
    command = example_command()

    service, executor, repository = build_service(
        command,
    )

    result = await service.verify_text(command)

    assert result.status == ProbeStatus.VERIFIED
    assert result.failure_reason is None
    assert result.reserved_tokens == 200
    assert result.actual_tokens == 60

    assert len(executor.calls) == 1
    assert len(repository.calls) == 1

    assert result.evidence is not None

    decision = result.evidence.decision

    assert decision.capability == ModelCapability.TEXT
    assert decision.kind == EvidenceKind.TECHNICAL_PROBE
    assert decision.observed_at == NOW
    assert decision.recorded_at == NOW

    assert decision.expires_at == (NOW + timedelta(hours=1))

    assert str(command.request_id) in decision.reference

    assert repository.reservation_ids == [
        command.request_id,
    ]


async def test_outer_whitespace_is_allowed() -> None:
    command = example_command()

    service, executor, repository = build_service(
        command,
    )

    executor.result = replace(
        executor.result,
        response=replace(
            executor.result.response,
            text=f"\n {build_probe_challenge(command)} \n",
        ),
    )

    result = await service.verify_text(command)

    assert result.status == ProbeStatus.VERIFIED
    assert len(repository.calls) == 1


@pytest.mark.parametrize(
    "text",
    [
        "Static response",
        "VAGUITO-incorrect",
        "Here is the requested answer.",
    ],
)
async def test_incorrect_text_does_not_record_evidence(
    text: str,
) -> None:
    command = example_command()

    service, executor, repository = build_service(
        command,
    )

    executor.result = replace(
        executor.result,
        response=replace(
            executor.result.response,
            text=text,
        ),
    )

    result = await service.verify_text(command)

    assert result.status == ProbeStatus.FAILED

    assert result.failure_reason == ProbeFailureReason.UNEXPECTED_TEXT

    assert result.evidence is None
    assert repository.calls == []


@pytest.mark.parametrize(
    "reason",
    [
        FinishReason.MAX_TOKENS,
        FinishReason.SAFETY,
        FinishReason.OTHER,
    ],
)
async def test_incomplete_response_does_not_record_evidence(
    reason: FinishReason,
) -> None:
    command = example_command()

    service, executor, repository = build_service(
        command,
    )

    executor.result = replace(
        executor.result,
        response=replace(
            executor.result.response,
            finish_reason=reason,
        ),
    )

    result = await service.verify_text(command)

    assert result.failure_reason == ProbeFailureReason.INCOMPLETE_RESPONSE

    assert repository.calls == []


async def test_unknown_usage_does_not_record_evidence() -> None:
    command = example_command()

    service, executor, repository = build_service(
        command,
    )

    executor.result = replace(
        executor.result,
        response=replace(
            executor.result.response,
            usage=None,
        ),
    )

    result = await service.verify_text(command)

    assert result.failure_reason == ProbeFailureReason.UNKNOWN_USAGE

    assert repository.calls == []


async def test_mismatched_usage_does_not_record_evidence() -> None:
    command = example_command()

    service, executor, repository = build_service(
        command,
    )

    executor.result = replace(
        executor.result,
        response=replace(
            executor.result.response,
            usage=TokenUsage(total_tokens=61),
        ),
    )

    result = await service.verify_text(command)

    assert result.failure_reason == ProbeFailureReason.INVALID_EXECUTION

    assert repository.calls == []


async def test_budget_overrun_does_not_record_evidence() -> None:
    command = example_command()

    service, executor, repository = build_service(
        command,
    )

    executor.result = replace(
        executor.result,
        response=replace(
            executor.result.response,
            usage=TokenUsage(total_tokens=300),
        ),
        reservation=replace(
            executor.result.reservation,
            actual_tokens=300,
            accounted_tokens=300,
        ),
    )

    result = await service.verify_text(command)

    assert result.failure_reason == ProbeFailureReason.BUDGET_OVERRUN

    assert result.actual_tokens == 300
    assert repository.calls == []


async def test_inference_cannot_create_probe_evidence() -> None:
    command = example_command()

    service, executor, repository = build_service(
        command,
    )

    executor.result = replace(
        executor.result,
        reservation=replace(
            executor.result.reservation,
            mode=ExecutionMode.INFERENCE,
        ),
    )

    result = await service.verify_text(command)

    assert result.failure_reason == ProbeFailureReason.INVALID_EXECUTION

    assert repository.calls == []


async def test_wrong_request_id_cannot_create_evidence() -> None:
    command = example_command()

    service, executor, repository = build_service(
        command,
    )

    executor.result = replace(
        executor.result,
        reservation_id=uuid4(),
    )

    result = await service.verify_text(command)

    assert result.failure_reason == ProbeFailureReason.INVALID_EXECUTION

    assert repository.calls == []


async def test_provider_failure_does_not_create_evidence() -> None:
    command = example_command()

    service, executor, repository = build_service(
        command,
    )

    executor.error = ExecutionTimeoutError(
        "Simulated timeout.",
    )

    with pytest.raises(ExecutionTimeoutError):
        await service.verify_text(command)

    assert repository.calls == []


async def test_evidence_conflict_does_not_repeat_execution() -> None:
    command = example_command()

    service, executor, repository = build_service(
        command,
    )

    repository.error = TechnicalEvidenceConflict(
        "Catalog revision changed.",
    )

    with pytest.raises(TechnicalEvidenceConflict):
        await service.verify_text(command)

    assert len(executor.calls) == 1
    assert len(repository.calls) == 1
