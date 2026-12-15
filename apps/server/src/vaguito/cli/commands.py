import argparse
import json
from dataclasses import asdict

from vaguito.infrastructure.security.credentials import (
    validate_credential_reference,
)
from vaguito.modules.ai.application.catalog_admin import (
    CatalogAdminService,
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

    catalog_sync = commands.add_parser(
        "catalog-sync",
        help="Synchronize a provider model catalog.",
    )

    catalog_sync.add_argument(
        "--provider",
        required=True,
    )

    model_list = commands.add_parser(
        "model-list",
        help="List stored AI models.",
    )

    model_list.add_argument(
        "--provider",
        required=True,
    )

    return parser


def print_json(data: object) -> None:
    print(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
            default=str,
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
                {
                    "id": str(provider.id),
                    "slug": provider.slug,
                    "display_name": provider.display_name,
                    "adapter": provider.adapter,
                    "enabled": provider.enabled,
                }
            )

        case "provider-list":
            providers = await admin.list_providers()

            print_json(
                [
                    {
                        "id": str(provider.id),
                        "slug": provider.slug,
                        "display_name": provider.display_name,
                        "adapter": provider.adapter,
                        "enabled": provider.enabled,
                    }
                    for provider in providers
                ]
            )

        case "catalog-sync":
            result = await admin.synchronize(
                str(args.provider),
            )

            print_json(asdict(result))

        case "model-list":
            models = await admin.list_models(
                str(args.provider),
            )

            print_json(
                [
                    {
                        "id": str(model.id),
                        "external_id": model.external_id,
                        "display_name": model.display_name,
                        "source": model.source.value,
                        "enabled": model.enabled,
                        "available": model.available,
                        "capabilities": model.capabilities,
                        "supported_operations": model.supported_operations,
                        "input_token_limit": model.input_token_limit,
                        "output_token_limit": model.output_token_limit,
                        "discovered_at": model.discovered_at,
                        "last_seen_at": model.last_seen_at,
                        "last_verified_at": model.last_verified_at,
                    }
                    for model in models
                ]
            )

        case _:
            raise ValueError("Unsupported command.")
