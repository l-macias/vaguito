from uuid import UUID, uuid4

import pytest
from vaguito.modules.ai.cli.probe import (
    build_parser,
    run,
)
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
)


def valid_arguments() -> list[str]:
    return [
        "text",
        "--provider",
        "test-provider",
        "--model",
        "models/test-model",
        "--request-id",
        str(uuid4()),
        "--max-output-tokens",
        "64",
        "--evidence-ttl-seconds",
        "3600",
        "--timeout-seconds",
        "5",
        "--confirm-external",
    ]


def test_parser_accepts_explicit_probe_configuration() -> None:
    args = build_parser().parse_args(
        valid_arguments(),
    )

    assert args.command == "text"
    assert args.provider == "test-provider"
    assert args.model == "models/test-model"
    assert isinstance(args.request_id, UUID)
    assert args.max_output_tokens == 64
    assert args.evidence_ttl_seconds == 3600
    assert args.timeout_seconds == 5.0
    assert args.confirm_external is True


def test_parser_requires_external_confirmation() -> None:
    arguments = valid_arguments()
    arguments.remove("--confirm-external")

    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(arguments)

    assert exc.value.code == 2


def test_parser_rejects_invalid_uuid() -> None:
    arguments = valid_arguments()

    position = arguments.index(
        "--request-id",
    )

    arguments[position + 1] = "invalid-uuid"

    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(arguments)

    assert exc.value.code == 2


async def test_disabled_gemini_rejects_probe() -> None:
    args = build_parser().parse_args(
        valid_arguments(),
    )

    with pytest.raises(
        ExecutionConfigurationError,
        match="disabled",
    ):
        await run(args)


async def test_run_requires_external_confirmation() -> None:
    args = build_parser().parse_args(
        valid_arguments(),
    )

    args.confirm_external = False

    with pytest.raises(
        ExecutionConfigurationError,
        match="confirmation",
    ):
        await run(args)


async def test_invalid_timeout_prevents_probe() -> None:
    args = build_parser().parse_args(
        valid_arguments(),
    )

    args.timeout_seconds = float("inf")

    with pytest.raises(
        ExecutionConfigurationError,
        match="timeout",
    ):
        await run(args)


async def test_free_only_configuration_is_required(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "VAGUITO_AI_FREE_ONLY",
        "false",
    )

    args = build_parser().parse_args(
        valid_arguments(),
    )

    with pytest.raises(
        ExecutionConfigurationError,
        match="free-only",
    ):
        await run(args)
