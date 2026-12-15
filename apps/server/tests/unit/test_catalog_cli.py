import pytest
from vaguito.cli.commands import build_parser


def test_provider_registration_arguments() -> None:
    parser = build_parser()

    args = parser.parse_args(
        [
            "provider-add",
            "--slug",
            "example",
            "--name",
            "Example Provider",
            "--adapter",
            "test",
            "--credential-ref",
            "VAGUITO_SECRET_TEST",
        ]
    )

    assert args.command == "provider-add"
    assert args.slug == "example"
    assert args.adapter == "test"
    assert args.credential_ref == "VAGUITO_SECRET_TEST"


@pytest.mark.parametrize(
    "reference",
    ["PATH", "HOME", "invalid-secret"],
)
def test_invalid_credential_reference(
    reference: str,
) -> None:
    parser = build_parser()

    with pytest.raises(SystemExit) as exc:
        parser.parse_args(
            [
                "provider-add",
                "--slug",
                "example",
                "--name",
                "Example",
                "--adapter",
                "test",
                "--credential-ref",
                reference,
            ]
        )

    assert exc.value.code == 2


@pytest.mark.parametrize(
    "command",
    ["catalog-sync", "model-list"],
)
def test_provider_argument_is_required(
    command: str,
) -> None:
    parser = build_parser()

    with pytest.raises(SystemExit) as exc:
        parser.parse_args([command])

    assert exc.value.code == 2


def test_provider_listing_arguments() -> None:
    parser = build_parser()

    args = parser.parse_args(["provider-list"])

    assert args.command == "provider-list"
