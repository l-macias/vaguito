from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from vaguito.modules.ai.domain.capabilities import (
    CapabilityEvidence,
    CapabilitySnapshot,
    CapabilityStatus,
    EvidenceDecision,
    EvidenceKind,
    build_capability_report,
    evaluate_evidence,
)
from vaguito.modules.ai.domain.entities import Model
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.exceptions import DomainValidationError

NOW = datetime(
    2026,
    12,
    15,
    12,
    0,
    tzinfo=UTC,
)

EXPIRATION = NOW + timedelta(days=30)


def example_model() -> Model:
    return Model(
        provider_id=uuid4(),
        external_id="models/example",
        display_name="Example Model",
        capabilities=("embeddings",),
    )


def example_decision(
    kind: EvidenceKind = EvidenceKind.OPERATOR_ATTESTATION,
) -> EvidenceDecision:
    return EvidenceDecision(
        capability=ModelCapability.AUDIO_OUTPUT,
        kind=kind,
        reference="Example evidence",
        recorded_at=NOW,
        observed_at=(None if kind == EvidenceKind.REVOCATION else NOW),
        expires_at=(None if kind == EvidenceKind.REVOCATION else EXPIRATION),
    )


def example_evidence(
    model: Model,
    revision: int = 1,
    kind: EvidenceKind = EvidenceKind.OPERATOR_ATTESTATION,
) -> CapabilityEvidence:
    return CapabilityEvidence(
        id=uuid4(),
        model_id=model.id,
        revision=revision,
        decision=example_decision(kind),
    )


def test_missing_evidence_is_unverified() -> None:
    assert evaluate_evidence(None, NOW) == CapabilityStatus.UNVERIFIED


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        (
            EvidenceKind.OPERATOR_ATTESTATION,
            CapabilityStatus.ATTESTED,
        ),
        (
            EvidenceKind.TECHNICAL_PROBE,
            CapabilityStatus.VERIFIED,
        ),
        (
            EvidenceKind.REVOCATION,
            CapabilityStatus.REVOKED,
        ),
    ],
)
def test_evidence_kind_determines_status(
    kind: EvidenceKind,
    expected: CapabilityStatus,
) -> None:
    evidence = example_evidence(
        example_model(),
        kind=kind,
    )

    assert (
        evaluate_evidence(
            evidence,
            NOW,
        )
        == expected
    )


def test_expiration_boundary() -> None:
    evidence = example_evidence(
        example_model(),
        kind=EvidenceKind.TECHNICAL_PROBE,
    )

    assert (
        evaluate_evidence(
            evidence,
            EXPIRATION - timedelta(microseconds=1),
        )
        == CapabilityStatus.VERIFIED
    )

    assert (
        evaluate_evidence(
            evidence,
            EXPIRATION,
        )
        == CapabilityStatus.EXPIRED
    )


def test_future_evidence_is_not_trusted() -> None:
    evidence = example_evidence(
        example_model(),
        kind=EvidenceKind.TECHNICAL_PROBE,
    )

    assert (
        evaluate_evidence(
            evidence,
            NOW - timedelta(seconds=1),
        )
        == CapabilityStatus.UNVERIFIED
    )


def test_naive_observation_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_decision(),
            observed_at=NOW.replace(
                tzinfo=None,
            ),
        )


def test_future_observation_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_decision(),
            observed_at=NOW + timedelta(seconds=1),
        )


def test_already_expired_evidence_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_decision(),
            expires_at=NOW,
        )


def test_missing_expiration_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_decision(),
            expires_at=None,
        )


def test_revocation_cannot_have_expiration() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_decision(
                EvidenceKind.REVOCATION,
            ),
            expires_at=EXPIRATION,
        )


def test_blank_reference_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_decision(),
            reference="",
        )


def test_catalog_hints_are_not_verified_evidence() -> None:
    model = example_model()

    report = build_capability_report(
        CapabilitySnapshot(
            model=model,
            evidence=(),
        ),
        NOW,
    )

    assert report.catalog_hints == ("embeddings",)

    assert len(report.capabilities) == len(
        ModelCapability,
    )

    assert all(
        assessment.status == CapabilityStatus.UNVERIFIED for assessment in report.capabilities
    )


def test_revocation_overrides_previous_verification() -> None:
    model = example_model()

    verified = example_evidence(
        model,
        revision=1,
        kind=EvidenceKind.TECHNICAL_PROBE,
    )

    revoked = example_evidence(
        model,
        revision=2,
        kind=EvidenceKind.REVOCATION,
    )

    report = build_capability_report(
        CapabilitySnapshot(
            model=model,
            evidence=(revoked, verified),
        ),
        NOW,
    )

    assessment = next(
        item for item in report.capabilities if item.capability == ModelCapability.AUDIO_OUTPUT
    )

    assert assessment.status == CapabilityStatus.REVOKED
    assert assessment.latest_evidence == revoked


def test_expired_latest_evidence_does_not_restore_old_permission() -> None:
    model = example_model()

    older = example_evidence(
        model,
        revision=1,
        kind=EvidenceKind.TECHNICAL_PROBE,
    )

    newer = replace(
        example_evidence(
            model,
            revision=2,
            kind=EvidenceKind.TECHNICAL_PROBE,
        ),
        decision=replace(
            example_decision(
                EvidenceKind.TECHNICAL_PROBE,
            ),
            expires_at=NOW + timedelta(days=1),
        ),
    )

    report = build_capability_report(
        CapabilitySnapshot(
            model=model,
            evidence=(older, newer),
        ),
        NOW + timedelta(days=2),
    )

    assessment = next(
        item for item in report.capabilities if item.capability == ModelCapability.AUDIO_OUTPUT
    )

    assert assessment.status == CapabilityStatus.EXPIRED
    assert assessment.latest_evidence == newer


def test_evidence_from_another_model_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        build_capability_report(
            CapabilitySnapshot(
                model=example_model(),
                evidence=(
                    example_evidence(
                        example_model(),
                    ),
                ),
            ),
            NOW,
        )
