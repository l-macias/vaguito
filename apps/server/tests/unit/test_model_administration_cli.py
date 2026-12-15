from uuid import uuid4

import pytest
from vaguito.cli.commands import build_parser
from vaguito.modules.ai.application.schemas import (
    ModelOutput,
    ProviderOutput,
)
from vaguito.modules.ai.domain.credential_reference import (
    validate_credential_reference,
)
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.provider_errors import (
    ProviderConfigurationError,
)


@pytest.mark.parametrize(
    "command",
    [
        "provider-enable",
        "provider-disable",
    ],
)
def test_provider_authorization_arguments(
    command: str,
) -> None:
    args = build_parser().parse_args(
        [
            command,
            "--provider",
            "example",
        ]
    )

    assert args.command == command
    assert args.provider == "example"


@pytest.mark.parametrize(
    "command",
    [
        "model-add",
        "model-update",
    ],
)
def test_model_metadata_arguments(
    command: str,
) -> None:
    args = build_parser().parse_args(
        [
            command,
            "--provider",
            "example",
            "--model",
            "models/example",
            "--name",
            "Example Model",
        ]
    )

    assert args.command == command
    assert args.model == "models/example"
    assert args.name == "Example Model"


@pytest.mark.parametrize(
    "command",
    [
        "model-enable",
        "model-disable",
    ],
)
def test_model_authorization_arguments(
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


def test_audit_arguments() -> None:
    args = build_parser().parse_args(
        [
            "audit-list",
            "--provider",
            "example",
            "--limit",
            "10",
        ]
    )

    assert args.command == "audit-list"
    assert args.limit == 10


def test_provider_output_excludes_private_fields() -> None:
    provider = Provider(
        slug="example",
        display_name="Example Provider",
        adapter="gemini",
        credential_ref="VAGUITO_SECRET_TEST",
        settings={
            "private_value": "must-not-be-exposed",
        },
    )

    output = ProviderOutput.model_validate(
        provider,
    ).model_dump_json()

    assert "credential_ref" not in output
    assert "VAGUITO_SECRET_TEST" not in output
    assert "settings" not in output
    assert "must-not-be-exposed" not in output


def test_model_output_is_json_compatible() -> None:
    model = Model(
        provider_id=uuid4(),
        external_id="models/example",
        display_name="Example Model",
    )

    output = ModelOutput.model_validate(
        model,
    ).model_dump(mode="json")

    assert output["id"] == str(model.id)
    assert output["source"] == "manual"
    assert output["enabled"] is False
    assert output["available"] is False
    assert output["capabilities"] == []


def test_credential_reference_length_is_validated() -> None:
    reference = "VAGUITO_SECRET_" + ("X" * 128)

    with pytest.raises(ProviderConfigurationError):
        validate_credential_reference(reference)
