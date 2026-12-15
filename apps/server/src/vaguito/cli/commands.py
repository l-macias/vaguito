import argparse
import json

from vaguito.cli.capability_commands import (
    register_capability_commands,
)
from vaguito.modules.ai.application.catalog_admin import (
    CatalogAdminService,
)
from vaguito.modules.ai.application.schemas import (
    AuditEventOutput,
    CatalogSyncOutput,
    ModelOutput,
    ProviderOutput,
)
from vaguito.modules.ai.domain.credential_reference import (
    validate_credential_reference,
)
from vaguito.modules.ai.domain.provider_errors import (
    ProviderConfigurationError,
)


def credential_reference(value: str) -> str:
    try:
        validate_credential_reference(value)
    except ProviderConfigurationError:
        raise argparse.ArgumentTypeError(
            "Credential references must use the VAGUITO_SECRET_ prefix."
        ) from None

    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vaguito",
        description="Vaguito administrative interface.",
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    provider_add = commands.add_parser(
        "provider-add",
        help="Register an AI provider.",
    )

    provider_add.add_argument("--slug", required=True)
    provider_add.add_argument("--name", required=True)
    provider_add.add_argument("--adapter", required=True)

    provider_add.add_argument(
        "--credential-ref",
        required=True,
        type=credential_reference,
    )

    commands.add_parser(
        "provider-list",
        help="List registered AI providers.",
    )

    for command in (
        "provider-enable",
        "provider-disable",
        "catalog-sync",
        "model-list",
    ):
        subparser = commands.add_parser(command)

        subparser.add_argument(
            "--provider",
            required=True,
        )

    for command in (
        "model-add",
        "model-update",
        "model-enable",
        "model-disable",
    ):
        subparser = commands.add_parser(command)

        subparser.add_argument(
            "--provider",
            required=True,
        )

        subparser.add_argument(
            "--model",
            required=True,
        )

        if command in ("model-add", "model-update"):
            subparser.add_argument(
                "--name",
                required=True,
            )

    audit_list = commands.add_parser(
        "audit-list",
        help="List administrative audit events.",
    )

    audit_list.add_argument(
        "--provider",
        required=True,
    )

    audit_list.add_argument(
        "--limit",
        type=int,
        default=50,
    )

    register_capability_commands(
        commands.add_parser,
    )

    return parser


def print_json(data: object) -> None:
    print(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
    )


async def execute_command(
    args: argparse.Namespace,
    admin: CatalogAdminService,
) -> None:
    command = str(args.command)

    match command:
        case "provider-add":
            provider = await admin.register_provider(
                slug=str(args.slug),
                display_name=str(args.name),
                adapter=str(args.adapter),
                credential_ref=str(args.credential_ref),
            )

            print_json(
                ProviderOutput.model_validate(
                    provider,
                ).model_dump(mode="json")
            )

        case "provider-list":
            providers = await admin.list_providers()

            print_json(
                [
                    ProviderOutput.model_validate(
                        provider,
                    ).model_dump(mode="json")
                    for provider in providers
                ]
            )

        case "provider-enable" | "provider-disable":
            provider = await admin.set_provider_enabled(
                provider_slug=str(args.provider),
                enabled=command == "provider-enable",
            )

            print_json(
                ProviderOutput.model_validate(
                    provider,
                ).model_dump(mode="json")
            )

        case "catalog-sync":
            result = await admin.synchronize(
                str(args.provider),
            )

            print_json(
                CatalogSyncOutput.model_validate(
                    result,
                ).model_dump(mode="json")
            )

        case "model-list":
            models = await admin.list_models(
                str(args.provider),
            )

            print_json(
                [
                    ModelOutput.model_validate(
                        model,
                    ).model_dump(mode="json")
                    for model in models
                ]
            )

        case "model-add":
            model = await admin.register_model(
                provider_slug=str(args.provider),
                external_id=str(args.model),
                display_name=str(args.name),
            )

            print_json(
                ModelOutput.model_validate(
                    model,
                ).model_dump(mode="json")
            )

        case "model-update":
            model = await admin.update_model_name(
                provider_slug=str(args.provider),
                external_id=str(args.model),
                display_name=str(args.name),
            )

            print_json(
                ModelOutput.model_validate(
                    model,
                ).model_dump(mode="json")
            )

        case "model-enable" | "model-disable":
            model = await admin.set_model_enabled(
                provider_slug=str(args.provider),
                external_id=str(args.model),
                enabled=command == "model-enable",
            )

            print_json(
                ModelOutput.model_validate(
                    model,
                ).model_dump(mode="json")
            )

        case "audit-list":
            events = await admin.list_audit_events(
                provider_slug=str(args.provider),
                limit=int(args.limit),
            )

            print_json(
                [
                    AuditEventOutput.model_validate(
                        event,
                    ).model_dump(mode="json")
                    for event in events
                ]
            )

        case _:
            raise ValueError("Unsupported command.")
