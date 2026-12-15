from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from vaguito.cli.economic import build_parser
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicPolicyDenied,
    ExecutionMode,
    PolicyDecision,
    QuotaConsumption,
    QuotaExceeded,
    QuotaLimits,
    ensure_policy_allows,
    ensure_quota_available,
)
from vaguito.modules.ai.domain.exceptions import DomainValidationError

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)

LIMITS = QuotaLimits(
    rpm=5,
    tpm=1000,
    rpd=20,
)


def free_policy() -> PolicyDecision:
    return PolicyDecision(
        classification=EconomicClassification.FREE_CONFIRMED,
        reference="Simulated free tier confirmation",
        expires_at=NOW + timedelta(days=7),
        allow_probe=True,
    )


def empty_consumption() -> QuotaConsumption:
    return QuotaConsumption(
        minute_requests=0,
        minute_tokens=0,
        daily_requests=0,
    )


@pytest.mark.parametrize(
    "classification",
    [
        EconomicClassification.UNKNOWN,
        EconomicClassification.PAID,
        EconomicClassification.REVOKED,
    ],
)
def test_non_free_policy_is_denied(
    classification: EconomicClassification,
) -> None:
    decision = replace(
        free_policy(),
        classification=classification,
        allow_probe=False,
    )

    with pytest.raises(EconomicPolicyDenied):
        ensure_policy_allows(
            decision,
            ExecutionMode.PROBE,
            NOW,
        )


def test_free_probe_is_allowed() -> None:
    ensure_policy_allows(
        free_policy(),
        ExecutionMode.PROBE,
        NOW,
    )


def test_probe_policy_does_not_authorize_inference() -> None:
    with pytest.raises(EconomicPolicyDenied):
        ensure_policy_allows(
            free_policy(),
            ExecutionMode.INFERENCE,
            NOW,
        )


def test_expiration_boundary_is_denied() -> None:
    decision = free_policy()

    with pytest.raises(EconomicPolicyDenied):
        ensure_policy_allows(
            decision,
            ExecutionMode.PROBE,
            decision.expires_at,
        )


def test_non_free_policy_cannot_grant_permission() -> None:
    with pytest.raises(DomainValidationError):
        replace(
            free_policy(),
            classification=EconomicClassification.PAID,
        )


@pytest.mark.parametrize(
    "field_name",
    ["rpm", "tpm", "rpd"],
)
def test_invalid_quota_limits(
    field_name: str,
) -> None:
    with pytest.raises(DomainValidationError):
        replace(
            LIMITS,
            **{field_name: 0},
        )


def test_exact_quota_boundary_is_allowed() -> None:
    ensure_quota_available(
        LIMITS,
        QuotaConsumption(
            minute_requests=4,
            minute_tokens=900,
            daily_requests=19,
        ),
        100,
    )


@pytest.mark.parametrize(
    ("consumption", "tokens", "message"),
    [
        (
            QuotaConsumption(
                minute_requests=5,
                minute_tokens=0,
                daily_requests=5,
            ),
            100,
            "RPM",
        ),
        (
            QuotaConsumption(
                minute_requests=1,
                minute_tokens=950,
                daily_requests=1,
            ),
            100,
            "TPM",
        ),
        (
            QuotaConsumption(
                minute_requests=0,
                minute_tokens=0,
                daily_requests=20,
            ),
            100,
            "RPD",
        ),
    ],
)
def test_quota_exceeded(
    consumption: QuotaConsumption,
    tokens: int,
    message: str,
) -> None:
    with pytest.raises(
        QuotaExceeded,
        match=message,
    ):
        ensure_quota_available(
            LIMITS,
            consumption,
            tokens,
        )


def test_single_request_cannot_exceed_tpm() -> None:
    with pytest.raises(QuotaExceeded):
        ensure_quota_available(
            LIMITS,
            empty_consumption(),
            1001,
        )


def test_group_cli_arguments() -> None:
    args = build_parser().parse_args(
        [
            "group-set",
            "--provider",
            "test",
            "--group",
            "shared",
            "--rpm",
            "5",
            "--tpm",
            "1000",
            "--rpd",
            "20",
        ]
    )

    assert args.command == "group-set"
    assert args.rpm == 5
    assert args.tpm == 1000
    assert args.rpd == 20
    assert args.acknowledge_block is False


def test_policy_cli_requires_explicit_operation() -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args(
            [
                "policy-set",
                "--provider",
                "test",
                "--model",
                "models/example",
                "--group",
                "shared",
                "--classification",
                "free_confirmed",
                "--reference",
                "Test confirmation",
                "--expires-at",
                "2027-01-01T12:00:00Z",
            ]
        )
