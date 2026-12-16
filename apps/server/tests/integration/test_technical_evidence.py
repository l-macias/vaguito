from collections.abc import AsyncGenerator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
)
from vaguito.modules.ai.application.inference_gateway import (
    InferenceGateway,
)
from vaguito.modules.ai.application.technical_verification import (
    TechnicalVerificationService,
    build_probe_challenge,
    build_probe_request,
)
from vaguito.modules.ai.domain.capabilities import (
    CapabilityStatus,
    EvidenceDecision,
    EvidenceKind,
    evaluate_evidence,
)
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    PolicyDecision,
    QuotaLimits,
    ReservationStatus,
)
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    FinishReason,
    TextExecutionResult,
    TextGenerationRequest,
    TextGenerationResponse,
    TokenEstimate,
    TokenUsage,
)
from vaguito.modules.ai.domain.technical_probe import (
    ProbeFailureReason,
    ProbeStatus,
    TechnicalEvidenceConflict,
    TextProbeCommand,
)
from vaguito.modules.ai.infrastructure.composition import (
    build_catalog_admin,
    build_economic_governance,
)
from vaguito.modules.ai.infrastructure.execution_composition import (
    build_inference_gateway,
)
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    SQLAlchemyCapabilityRepository,
)
from vaguito.modules.ai.infrastructure.repositories.execution_targets import (
    SQLAlchemyExecutionTargetRepository,
)
from vaguito.modules.ai.infrastructure.repositories.recovery import (
    SQLAlchemyReservationRecoveryRepository,
)
from vaguito.modules.ai.infrastructure.repositories.technical_evidence import (
    SQLAlchemyTechnicalEvidenceRepository,
)

PROVIDER = "technical-provider"
MODEL = "models/technical-example"
GROUP = "technical-quota"


class SimulatedTextAdapter:
    adapter = "gemini"

    def __init__(self) -> None:
        self.calls = 0
        self.correct_response = True

    async def generate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TextGenerationResponse:
        self.calls += 1

        text = (
            request.messages[-1].content.splitlines()[-1]
            if self.correct_response
            else "Incorrect response"
        )

        return TextGenerationResponse(
            text=text,
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(total_tokens=40),
        )


class SimulatedEstimator:
    def estimate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TokenEstimate:
        return TokenEstimate(
            input_tokens=200,
            output_tokens=request.max_output_tokens,
        )


@dataclass(frozen=True, slots=True)
class TechnicalContext:
    targets: SQLAlchemyExecutionTargetRepository
    capabilities: SQLAlchemyCapabilityRepository
    evidence: SQLAlchemyTechnicalEvidenceRepository
    recovery: SQLAlchemyReservationRecoveryRepository
    gateway: InferenceGateway
    service: TechnicalVerificationService
    adapter: SimulatedTextAdapter
    command: TextProbeCommand


@pytest.fixture
async def technical_context(
    migrated_database: None,
) -> AsyncGenerator[TechnicalContext, None]:
    database = Database(
        get_settings().database_url,
    )

    try:
        admin = build_catalog_admin(
            database,
            get_settings(),
        )

        await admin.register_provider(
            slug=PROVIDER,
            display_name="Technical Provider",
            adapter="gemini",
            credential_ref="VAGUITO_SECRET_TEST",
        )

        await admin.register_model(
            provider_slug=PROVIDER,
            external_id=MODEL,
            display_name="Technical Model",
        )

        economics = build_economic_governance(
            database,
        )

        await economics.configure_group(
            provider_slug=PROVIDER,
            group_slug=GROUP,
            limits=QuotaLimits(
                rpm=5,
                tpm=2000,
                rpd=20,
            ),
        )

        await economics.configure_policy(
            provider_slug=PROVIDER,
            external_id=MODEL,
            group_slug=GROUP,
            operation=EconomicOperation.GENERATE_CONTENT,
            decision=PolicyDecision(
                classification=EconomicClassification.FREE_CONFIRMED,
                reference="Simulated technical probe authorization",
                expires_at=(datetime.now(UTC) + timedelta(days=1)),
                allow_probe=True,
            ),
        )

        targets = SQLAlchemyExecutionTargetRepository(
            database,
        )

        capabilities = SQLAlchemyCapabilityRepository(
            database,
        )

        evidence = SQLAlchemyTechnicalEvidenceRepository(
            database,
        )

        recovery = SQLAlchemyReservationRecoveryRepository(
            database,
        )

        adapter = SimulatedTextAdapter()

        registry = ExecutionRegistry()
        registry.register_text(adapter)

        gateway = build_inference_gateway(
            database,
            registry=registry,
            estimator=SimulatedEstimator(),
            timeout_seconds=5.0,
        )

        service = TechnicalVerificationService(
            targets=targets,
            executor=gateway,
            evidence=evidence,
        )

        command = TextProbeCommand(
            request_id=uuid4(),
            provider_slug=PROVIDER,
            external_id=MODEL,
            max_output_tokens=64,
            evidence_ttl_seconds=3600,
        )

        yield TechnicalContext(
            targets=targets,
            capabilities=capabilities,
            evidence=evidence,
            recovery=recovery,
            gateway=gateway,
            service=service,
            adapter=adapter,
            command=command,
        )

    finally:
        await database.close()


def build_decision(
    command: TextProbeCommand,
) -> EvidenceDecision:
    now = datetime.now(UTC)

    return EvidenceDecision(
        capability=ModelCapability.TEXT,
        kind=EvidenceKind.TECHNICAL_PROBE,
        reference=(f"text-probe:v1;reservation={command.request_id};challenge=exact-match"),
        observed_at=now,
        recorded_at=now,
        expires_at=(now + timedelta(hours=1)),
    )


async def execute_probe(
    context: TechnicalContext,
) -> TextExecutionResult:
    return await context.gateway.probe_text(
        build_probe_request(
            context.command,
            build_probe_challenge(context.command),
        ),
    )


async def test_successful_probe_persists_evidence(
    technical_context: TechnicalContext,
) -> None:
    context = technical_context

    result = await context.service.verify_text(
        context.command,
    )

    assert result.status == ProbeStatus.VERIFIED
    assert result.evidence is not None
    assert result.actual_tokens == 40
    assert result.reserved_tokens == 264

    history = await context.capabilities.list_history(
        PROVIDER,
        MODEL,
        100,
    )

    assert history == [result.evidence]

    assert (
        evaluate_evidence(
            history[0],
            datetime.now(UTC),
        )
        == CapabilityStatus.VERIFIED
    )

    record = await context.recovery.get_record(
        PROVIDER,
        context.command.request_id,
    )

    assert record.reservation.status == ReservationStatus.FINALIZED

    assert record.reservation.actual_tokens == 40
    assert context.adapter.calls == 1


async def test_failed_challenge_preserves_consumption(
    technical_context: TechnicalContext,
) -> None:
    context = technical_context

    context.adapter.correct_response = False

    result = await context.service.verify_text(
        context.command,
    )

    assert result.status == ProbeStatus.FAILED

    assert result.failure_reason == ProbeFailureReason.UNEXPECTED_TEXT

    history = await context.capabilities.list_history(
        PROVIDER,
        MODEL,
        100,
    )

    assert history == []

    record = await context.recovery.get_record(
        PROVIDER,
        context.command.request_id,
    )

    assert record.reservation.status == ReservationStatus.FINALIZED

    assert record.reservation.actual_tokens == 40
    assert context.adapter.calls == 1


async def test_revocation_prevents_stale_evidence(
    technical_context: TechnicalContext,
) -> None:
    context = technical_context

    target = await context.targets.resolve(
        PROVIDER,
        MODEL,
    )

    await execute_probe(context)

    revocation = await context.capabilities.append(
        PROVIDER,
        MODEL,
        EvidenceDecision(
            capability=ModelCapability.TEXT,
            kind=EvidenceKind.REVOCATION,
            reference="Concurrent administrative revocation",
            recorded_at=datetime.now(UTC),
        ),
    )

    with pytest.raises(
        TechnicalEvidenceConflict,
        match="revision",
    ):
        await context.evidence.record_verified_text(
            target=target,
            reservation_id=context.command.request_id,
            decision=build_decision(context.command),
        )

    history = await context.capabilities.list_history(
        PROVIDER,
        MODEL,
        100,
    )

    assert history == [revocation]

    assert (
        evaluate_evidence(
            revocation,
            datetime.now(UTC),
        )
        == CapabilityStatus.REVOKED
    )

    record = await context.recovery.get_record(
        PROVIDER,
        context.command.request_id,
    )

    assert record.reservation.actual_tokens == 40


async def test_missing_reservation_rolls_back_revision(
    technical_context: TechnicalContext,
) -> None:
    context = technical_context

    target = await context.targets.resolve(
        PROVIDER,
        MODEL,
    )

    with pytest.raises(
        TechnicalEvidenceConflict,
        match="reservation",
    ):
        await context.evidence.record_verified_text(
            target=target,
            reservation_id=context.command.request_id,
            decision=build_decision(context.command),
        )

    current = await context.targets.resolve(
        PROVIDER,
        MODEL,
    )

    assert current.catalog_revision == target.catalog_revision

    history = await context.capabilities.list_history(
        PROVIDER,
        MODEL,
        100,
    )

    assert history == []


async def test_same_reservation_cannot_create_two_evidences(
    technical_context: TechnicalContext,
) -> None:
    context = technical_context

    original = await context.service.verify_text(
        context.command,
    )

    current = await context.targets.resolve(
        PROVIDER,
        MODEL,
    )

    with pytest.raises(
        TechnicalEvidenceConflict,
        match="already exists",
    ):
        await context.evidence.record_verified_text(
            target=current,
            reservation_id=context.command.request_id,
            decision=build_decision(context.command),
        )

    history = await context.capabilities.list_history(
        PROVIDER,
        MODEL,
        100,
    )

    assert history == [original.evidence]

    after = await context.targets.resolve(
        PROVIDER,
        MODEL,
    )

    assert after.catalog_revision == current.catalog_revision
    assert context.adapter.calls == 1


async def test_invalid_evidence_reference_is_rejected(
    technical_context: TechnicalContext,
) -> None:
    context = technical_context

    target = await context.targets.resolve(
        PROVIDER,
        MODEL,
    )

    decision = replace(
        build_decision(context.command),
        reference="Unrelated evidence reference",
    )

    with pytest.raises(
        TechnicalEvidenceConflict,
        match="decision",
    ):
        await context.evidence.record_verified_text(
            target=target,
            reservation_id=context.command.request_id,
            decision=decision,
        )

    assert context.adapter.calls == 0


async def test_evidence_expires_at_configured_boundary(
    technical_context: TechnicalContext,
) -> None:
    context = technical_context

    result = await context.service.verify_text(
        context.command,
    )

    evidence = result.evidence

    assert evidence is not None

    expires_at = evidence.decision.expires_at

    assert expires_at is not None

    assert (
        evaluate_evidence(
            evidence,
            expires_at - timedelta(microseconds=1),
        )
        == CapabilityStatus.VERIFIED
    )

    assert (
        evaluate_evidence(
            evidence,
            expires_at,
        )
        == CapabilityStatus.EXPIRED
    )
