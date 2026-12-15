from datetime import UTC, datetime
from uuid import uuid4

import pytest
from vaguito.cli.commands import build_parser
from vaguito.modules.ai.application.capability_schemas import (
    CapabilityEvidenceOutput,
)
from vaguito.modules.ai.domain.capabilities import (
    CapabilityEvidence,
    EvidenceDecision,
    EvidenceKind,
)
from vaguito.modules.ai.domain.enums import ModelCapability


@pytest.mark.parametrize(
    "command",
    [
        "capability-report",
        "capability-history",
    ],
)
def test_read_commands(
    command: str,
) -> None:
    args = build_parser().parse_args(
        [
            command,
            "--provider",
            "example",
            "--model",
            "models/example",
        ]
    )

    assert args.command == command
    assert args.provider == "example"
    assert args.model == "models/example"


def test_attestation_arguments() -> None:
    args = build_parser().parse_args(
        [
            "capability-attest",
            "--provider",
            "example",
            "--model",
            "models/example",
            "--capability",
            "audio_output",
            "--reference",
            "Observed audio response",
            "--observed-at",
            "2026-12-15T12:00:00Z",
            "--expires-at",
            "2027-01-15T12:00:00Z",
        ]
    )

    assert args.capability == ModelCapability.AUDIO_OUTPUT

    assert args.observed_at == datetime(
        2026,
        12,
        15,
        12,
        0,
        tzinfo=UTC,
    )

    assert args.reference == "Observed audio response"


def test_naive_datetime_is_rejected() -> None:
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(
            [
                "capability-attest",
                "--provider",
                "example",
                "--model",
                "models/example",
                "--capability",
                "text",
                "--reference",
                "Example",
                "--observed-at",
                "2026-12-15T12:00:00",
                "--expires-at",
                "2027-01-15T12:00:00Z",
            ]
        )

    assert exc.value.code == 2


def test_unknown_capability_is_rejected() -> None:
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(
            [
                "capability-revoke",
                "--provider",
                "example",
                "--model",
                "models/example",
                "--capability",
                "unknown",
                "--reference",
                "Example",
            ]
        )

    assert exc.value.code == 2


def test_technical_verification_is_not_public_command() -> None:
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(
            ["capability-verify"],
        )

    assert exc.value.code == 2


def test_evidence_output_is_json_compatible() -> None:
    evidence = CapabilityEvidence(
        id=uuid4(),
        model_id=uuid4(),
        revision=1,
        decision=EvidenceDecision(
            capability=ModelCapability.AUDIO_OUTPUT,
            kind=EvidenceKind.REVOCATION,
            reference="Administrative revocation",
            recorded_at=datetime(
                2026,
                12,
                15,
                tzinfo=UTC,
            ),
        ),
    )

    output = CapabilityEvidenceOutput.model_validate(
        evidence,
    ).model_dump(mode="json")

    assert output["id"] == str(evidence.id)
    assert output["revision"] == 1

    assert output["decision"]["kind"] == "revocation"
    assert output["decision"]["capability"] == "audio_output"
    assert output["decision"]["expires_at"] is None
