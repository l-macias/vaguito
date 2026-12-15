from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from vaguito.cli.capability_commands import (
    execute_capability_command,
)
from vaguito.cli.commands import build_parser
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.capability_governance import (
    CapabilityGovernanceService,
)
from vaguito.modules.ai.application.capability_schemas import (
    CapabilityReportOutput,
)
from vaguito.modules.ai.application.catalog_admin import (
    CatalogAdminService,
)
from vaguito.modules.ai.domain.administration import AuditAction
from vaguito.modules.ai.domain.capabilities import (
    CapabilityEvidence,
    CapabilityStatus,
    EvidenceDecision,
    EvidenceKind,
)
from vaguito.modules.ai.domain.catalog import CatalogConflictError
from vaguito.modules.ai.domain.discovery import DiscoveredModel
from vaguito.modules.ai.domain.entities import Model
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.exceptions import CatalogNotFoundError
from vaguito.modules.ai.infrastructure.composition import (
    build_catalog_admin,
)
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    SQLAlchemyCapabilityRepository,
)
from vaguito.modules.ai.infrastructure.repositories.catalog import (
    SQLAlchemyCatalogSyncRepository,
)

PROVIDER_SLUG = "test-provider"
MODEL_ID = "models/test-model"

NOW = datetime(
    2026,
    12,
    15,
    12,
    0,
    tzinfo=UTC,
)

EXPIRES = NOW + timedelta(days=30)


def fixed_clock() -> datetime:
    return NOW


@dataclass(frozen=True, slots=True)
class CapabilityTestContext:
    database: Database
    admin: CatalogAdminService
    repository: SQLAlchemyCapabilityRepository
    governance: CapabilityGovernanceService
    model: Model


@pytest.fixture
async def capability_context(
    migrated_database: None,
) -> AsyncGenerator[CapabilityTestContext, None]:
    database = Database(
        get_settings().database_url,
    )

    try:
        admin = build_catalog_admin(
            database,
            get_settings(),
        )

        await admin.register_provider(
            slug=PROVIDER_SLUG,
            display_name="Test Provider",
            adapter="gemini",
            credential_ref="VAGUITO_SECRET_TEST",
        )

        model = await admin.register_model(
            provider_slug=PROVIDER_SLUG,
            external_id=MODEL_ID,
            display_name="Test Model",
        )

        repository = SQLAlchemyCapabilityRepository(
            database,
        )

        governance = CapabilityGovernanceService(
            repository=repository,
            clock=fixed_clock,
        )

        yield CapabilityTestContext(
            database=database,
            admin=admin,
            repository=repository,
            governance=governance,
            model=model,
        )

    finally:
        await database.close()


async def attest_audio(
    context: CapabilityTestContext,
) -> CapabilityEvidence:
    return await context.governance.attest(
        provider_slug=PROVIDER_SLUG,
        external_id=MODEL_ID,
        capability=ModelCapability.AUDIO_OUTPUT,
        reference="Observed audio response",
        observed_at=NOW,
        expires_at=EXPIRES,
    )


async def audio_status(
    governance: CapabilityGovernanceService,
) -> CapabilityStatus:
    report = await governance.report(
        PROVIDER_SLUG,
        MODEL_ID,
    )

    return next(
        assessment.status
        for assessment in report.capabilities
        if assessment.capability == ModelCapability.AUDIO_OUTPUT
    )


async def test_attestation_is_persisted_and_audited(
    capability_context: CapabilityTestContext,
) -> None:
    context = capability_context

    evidence = await attest_audio(context)

    assert evidence.model_id == context.model.id
    assert evidence.revision == 2

    assert evidence.decision.kind == EvidenceKind.OPERATOR_ATTESTATION

    history = await context.governance.history(
        PROVIDER_SLUG,
        MODEL_ID,
        50,
    )

    assert history == [evidence]

    assert await audio_status(context.governance) == CapabilityStatus.ATTESTED

    models = await context.admin.list_models(
        PROVIDER_SLUG,
    )

    assert models == [context.model]

    events = await context.admin.list_audit_events(
        PROVIDER_SLUG,
        50,
    )

    assert events[0].action == AuditAction.CAPABILITY_ATTESTED
    assert events[0].revision == evidence.revision

    assert events[0].details["evidence_id"] == str(
        evidence.id,
    )


async def test_revocation_preserves_history(
    capability_context: CapabilityTestContext,
) -> None:
    context = capability_context

    attested = await attest_audio(context)

    revoked = await context.governance.revoke(
        provider_slug=PROVIDER_SLUG,
        external_id=MODEL_ID,
        capability=ModelCapability.AUDIO_OUTPUT,
        reference="Capability withdrawn",
    )

    assert await audio_status(context.governance) == CapabilityStatus.REVOKED

    history = await context.governance.history(
        PROVIDER_SLUG,
        MODEL_ID,
        50,
    )

    assert history == [
        revoked,
        attested,
    ]

    snapshot = await context.repository.get_snapshot(
        PROVIDER_SLUG,
        MODEL_ID,
    )

    assert snapshot.evidence == (revoked,)

    events = await context.admin.list_audit_events(
        PROVIDER_SLUG,
        50,
    )

    assert events[0].action == AuditAction.CAPABILITY_REVOKED


async def test_expiration_is_evaluated_at_read_time(
    capability_context: CapabilityTestContext,
) -> None:
    context = capability_context

    await attest_audio(context)

    later = CapabilityGovernanceService(
        repository=context.repository,
        clock=lambda: EXPIRES,
    )

    assert await audio_status(later) == CapabilityStatus.EXPIRED

    history = await later.history(
        PROVIDER_SLUG,
        MODEL_ID,
        50,
    )

    assert len(history) == 1


async def test_capabilities_are_independent(
    capability_context: CapabilityTestContext,
) -> None:
    context = capability_context

    await attest_audio(context)

    await context.governance.attest(
        provider_slug=PROVIDER_SLUG,
        external_id=MODEL_ID,
        capability=ModelCapability.VISION,
        reference="Observed image interpretation",
        observed_at=NOW,
        expires_at=EXPIRES,
    )

    await context.governance.revoke(
        provider_slug=PROVIDER_SLUG,
        external_id=MODEL_ID,
        capability=ModelCapability.AUDIO_OUTPUT,
        reference="Audio withdrawn",
    )

    report = await context.governance.report(
        PROVIDER_SLUG,
        MODEL_ID,
    )

    statuses = {item.capability: item.status for item in report.capabilities}

    assert statuses[ModelCapability.AUDIO_OUTPUT] == CapabilityStatus.REVOKED

    assert statuses[ModelCapability.VISION] == CapabilityStatus.ATTESTED

    assert statuses[ModelCapability.AUDIO_INPUT] == CapabilityStatus.UNVERIFIED


async def test_evidence_invalidates_old_catalog_snapshot(
    capability_context: CapabilityTestContext,
) -> None:
    context = capability_context

    catalog = SQLAlchemyCatalogSyncRepository(
        context.database,
    )

    snapshot = await catalog.get_snapshot(
        context.model.provider_id,
    )

    await attest_audio(context)

    with pytest.raises(CatalogConflictError):
        await catalog.synchronize(
            snapshot,
            (
                DiscoveredModel(
                    external_id="models/stale",
                    display_name="Stale Model",
                ),
            ),
            NOW,
        )

    models = await context.admin.list_models(
        PROVIDER_SLUG,
    )

    assert models == [context.model]


async def test_catalog_sync_preserves_capability_evidence(
    capability_context: CapabilityTestContext,
) -> None:
    context = capability_context

    evidence = await attest_audio(context)

    catalog = SQLAlchemyCatalogSyncRepository(
        context.database,
    )

    await catalog.synchronize(
        await catalog.get_snapshot(
            context.model.provider_id,
        ),
        (
            DiscoveredModel(
                external_id=MODEL_ID,
                display_name="Updated Model",
                capabilities=("embeddings",),
                supported_operations=("embedContent",),
            ),
        ),
        NOW,
    )

    history = await context.governance.history(
        PROVIDER_SLUG,
        MODEL_ID,
        50,
    )

    assert history == [evidence]

    report = await context.governance.report(
        PROVIDER_SLUG,
        MODEL_ID,
    )

    assert report.catalog_hints == ("embeddings",)

    statuses = {item.capability: item.status for item in report.capabilities}

    assert statuses[ModelCapability.EMBEDDINGS] == CapabilityStatus.UNVERIFIED

    assert statuses[ModelCapability.AUDIO_OUTPUT] == CapabilityStatus.ATTESTED


async def test_audit_failure_rolls_back_evidence_and_revision(
    capability_context: CapabilityTestContext,
) -> None:
    context = capability_context

    catalog = SQLAlchemyCatalogSyncRepository(
        context.database,
    )

    before = await catalog.get_snapshot(
        context.model.provider_id,
    )

    with (
        patch.object(
            SQLAlchemyCapabilityRepository,
            "_record_audit",
            side_effect=RuntimeError(
                "Simulated audit failure",
            ),
        ),
        pytest.raises(RuntimeError),
    ):
        await attest_audio(context)

    after = await catalog.get_snapshot(
        context.model.provider_id,
    )

    assert after.revision == before.revision

    assert (
        await context.governance.history(
            PROVIDER_SLUG,
            MODEL_ID,
            50,
        )
        == []
    )


async def test_unknown_model_rolls_back_provider_revision(
    capability_context: CapabilityTestContext,
) -> None:
    context = capability_context

    catalog = SQLAlchemyCatalogSyncRepository(
        context.database,
    )

    before = await catalog.get_snapshot(
        context.model.provider_id,
    )

    with pytest.raises(CatalogNotFoundError):
        await context.governance.attest(
            provider_slug=PROVIDER_SLUG,
            external_id="models/missing",
            capability=ModelCapability.TEXT,
            reference="Test observation",
            observed_at=NOW,
            expires_at=EXPIRES,
        )

    after = await catalog.get_snapshot(
        context.model.provider_id,
    )

    assert after.revision == before.revision


async def test_internal_probe_evidence_is_supported(
    capability_context: CapabilityTestContext,
) -> None:
    context = capability_context

    evidence = await context.repository.append(
        PROVIDER_SLUG,
        MODEL_ID,
        EvidenceDecision(
            capability=ModelCapability.AUDIO_OUTPUT,
            kind=EvidenceKind.TECHNICAL_PROBE,
            reference="Simulated technical probe",
            recorded_at=NOW,
            observed_at=NOW,
            expires_at=EXPIRES,
        ),
    )

    assert await audio_status(context.governance) == CapabilityStatus.VERIFIED

    events = await context.admin.list_audit_events(
        PROVIDER_SLUG,
        50,
    )

    assert events[0].action == AuditAction.CAPABILITY_VERIFIED
    assert events[0].revision == evidence.revision


async def test_cli_report_serializes_effective_state(
    capability_context: CapabilityTestContext,
    capsys: pytest.CaptureFixture[str],
) -> None:
    context = capability_context

    await attest_audio(context)

    args = build_parser().parse_args(
        [
            "capability-report",
            "--provider",
            PROVIDER_SLUG,
            "--model",
            MODEL_ID,
        ]
    )

    await execute_capability_command(
        args,
        context.governance,
    )

    report = CapabilityReportOutput.model_validate_json(
        capsys.readouterr().out,
    )

    assert report.model_id == context.model.id

    audio = next(
        item for item in report.capabilities if item.capability == ModelCapability.AUDIO_OUTPUT
    )

    assert audio.status == CapabilityStatus.ATTESTED
