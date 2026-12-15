from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from vaguito.cli.recovery import build_parser
from vaguito.modules.ai.application.recovery_schemas import (
    RecoveryResultOutput,
)
from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    ExecutionMode,
    ReservationStatus,
    UsageReservation,
)
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.recovery import (
    RecoveryCommand,
    RecoveryDisposition,
    RecoveryResult,
    ReservationRecord,
)

NOW = datetime(
    2026,
    12,
    15,
    12,
    tzinfo=UTC,
)


def example_command() -> RecoveryCommand:
    return RecoveryCommand(
        provider_slug="example",
        reservation_id=uuid4(),
        minimum_age_seconds=120,
        reference="Simulated process interruption",
        confirm_offline=True,
    )


def example_record() -> ReservationRecord:
    return ReservationRecord(
        provider_slug="example",
        external_id="models/example",
        group_slug="shared",
        reservation=UsageReservation(
            id=uuid4(),
            model_id=uuid4(),
            group_id=uuid4(),
            policy_id=uuid4(),
            policy_revision=1,
            group_revision=1,
            mode=ExecutionMode.PROBE,
            operation=EconomicOperation.GENERATE_CONTENT,
            status=ReservationStatus.FINALIZED,
            reserved_tokens=100,
            accounted_tokens=100,
            actual_tokens=None,
            created_at=NOW,
            accounted_at=NOW,
            dispatched_at=NOW,
            finalized_at=NOW,
        ),
    )


def test_valid_recovery_command() -> None:
    command = example_command()

    assert command.confirm_offline
    assert command.minimum_age_seconds == 120


def test_recovery_requires_offline_confirmation() -> None:
    with pytest.raises(
        DomainValidationError,
        match="stopped",
    ):
        replace(
            example_command(),
            confirm_offline=False,
        )


@pytest.mark.parametrize(
    "seconds",
    [0, -1, 2_147_483_648],
)
def test_invalid_recovery_age(
    seconds: int,
) -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_command(),
            minimum_age_seconds=seconds,
        )


def test_blank_recovery_reference_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_command(),
            reference="",
        )


def test_blank_provider_is_rejected() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            example_command(),
            provider_slug="",
        )


@pytest.mark.parametrize(
    ("disposition", "changed"),
    [
        (
            RecoveryDisposition.CANCELLED,
            True,
        ),
        (
            RecoveryDisposition.FINALIZED_UNKNOWN,
            True,
        ),
        (
            RecoveryDisposition.ALREADY_TERMINAL,
            False,
        ),
    ],
)
def test_recovery_disposition(
    disposition: RecoveryDisposition,
    changed: bool,
) -> None:
    result = RecoveryResult(
        disposition=disposition,
        record=example_record(),
    )

    assert result.changed is changed


def test_recovery_output_serialization() -> None:
    result = RecoveryResult(
        disposition=(RecoveryDisposition.FINALIZED_UNKNOWN),
        record=example_record(),
    )

    output = RecoveryResultOutput.model_validate(
        result,
    ).model_dump(mode="json")

    assert output["changed"] is True

    assert output["disposition"] == "finalized_unknown"

    reservation = output["record"]["reservation"]

    assert reservation["actual_tokens"] is None
    assert reservation["accounted_tokens"] == 100
    assert reservation["status"] == "finalized"


def test_cli_list_filters_by_status() -> None:
    args = build_parser().parse_args(
        [
            "list",
            "--provider",
            "example",
            "--status",
            "dispatched",
            "--limit",
            "10",
        ]
    )

    assert args.command == "list"
    assert args.provider == "example"

    assert args.status == ReservationStatus.DISPATCHED

    assert args.limit == 10


def test_cli_recovery_confirmation_is_explicit() -> None:
    reservation_id = uuid4()

    args = build_parser().parse_args(
        [
            "recover",
            "--provider",
            "example",
            "--reservation",
            str(reservation_id),
            "--minimum-age-seconds",
            "120",
            "--reference",
            "Process stopped",
        ]
    )

    assert args.reservation == reservation_id
    assert args.confirm_offline is False


def test_cli_accepts_offline_confirmation() -> None:
    args = build_parser().parse_args(
        [
            "recover",
            "--provider",
            "example",
            "--reservation",
            str(uuid4()),
            "--minimum-age-seconds",
            "120",
            "--reference",
            "Process stopped",
            "--confirm-offline",
        ]
    )

    assert args.confirm_offline is True


def test_cli_rejects_invalid_reservation_id() -> None:
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(
            [
                "show",
                "--provider",
                "example",
                "--reservation",
                "not-a-uuid",
            ]
        )

    assert exc.value.code == 2
