import argparse
import asyncio
import json
from dataclasses import asdict
from datetime import datetime
from typing import cast

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from vaguito.cli.capability_commands import aware_datetime
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.economic_governance import (
    EconomicGovernanceService,
)
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    PolicyDecision,
    QuotaLimits,
)
from vaguito.modules.ai.domain.exceptions import AIDomainError
from vaguito.modules.ai.infrastructure.composition import (
    build_economic_governance,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vaguito-economic",
        description="Vaguito economic governance administration.",
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    group_set = commands.add_parser(
        "group-set",
        help="Configure local quota limits.",
    )

    group_set.add_argument("--provider", required=True)
    group_set.add_argument("--group", required=True)
    group_set.add_argument("--rpm", required=True, type=int)
    group_set.add_argument("--tpm", required=True, type=int)
    group_set.add_argument("--rpd", required=True, type=int)

    group_set.add_argument(
        "--acknowledge-block",
        action="store_true",
        help="Clear a preventive block after reviewing provider usage.",
    )

    group_list = commands.add_parser(
        "group-list",
        help="List quota groups.",
    )

    group_list.add_argument("--provider", required=True)

    policy_set = commands.add_parser(
        "policy-set",
        help="Configure a model operation policy.",
    )

    policy_set.add_argument("--provider", required=True)
    policy_set.add_argument("--model", required=True)
    policy_set.add_argument("--group", required=True)

    policy_set.add_argument(
        "--operation",
        required=True,
        type=EconomicOperation,
        choices=list(EconomicOperation),
    )

    policy_set.add_argument(
        "--classification",
        required=True,
        type=EconomicClassification,
        choices=list(EconomicClassification),
    )

    policy_set.add_argument(
        "--reference",
        required=True,
    )

    policy_set.add_argument(
        "--expires-at",
        required=True,
        type=aware_datetime,
    )

    policy_set.add_argument(
        "--allow-inference",
        action="store_true",
    )

    policy_set.add_argument(
        "--allow-probe",
        action="store_true",
    )

    policy_list = commands.add_parser(
        "policy-list",
        help="List model economic policies.",
    )

    policy_list.add_argument("--provider", required=True)
    policy_list.add_argument("--model", required=True)

    return parser


def print_json(value: object) -> None:
    print(
        json.dumps(
            value,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
            default=str,
        )
    )


async def execute(
    args: argparse.Namespace,
    service: EconomicGovernanceService,
) -> None:
    match str(args.command):
        case "group-set":
            group = await service.configure_group(
                provider_slug=str(args.provider),
                group_slug=str(args.group),
                limits=QuotaLimits(
                    rpm=int(args.rpm),
                    tpm=int(args.tpm),
                    rpd=int(args.rpd),
                ),
                acknowledge_block=bool(
                    args.acknowledge_block,
                ),
            )

            print_json(asdict(group))

        case "group-list":
            groups = await service.list_groups(
                str(args.provider),
            )

            print_json([asdict(group) for group in groups])

        case "policy-set":
            policy = await service.configure_policy(
                provider_slug=str(args.provider),
                external_id=str(args.model),
                group_slug=str(args.group),
                operation=EconomicOperation(
                    str(args.operation),
                ),
                decision=PolicyDecision(
                    classification=EconomicClassification(
                        str(args.classification),
                    ),
                    reference=str(args.reference),
                    expires_at=cast(
                        datetime,
                        args.expires_at,
                    ),
                    allow_inference=bool(
                        args.allow_inference,
                    ),
                    allow_probe=bool(args.allow_probe),
                ),
            )

            print_json(asdict(policy))

        case "policy-list":
            policies = await service.list_policies(
                str(args.provider),
                str(args.model),
            )

            print_json([asdict(policy) for policy in policies])

        case _:
            raise ValueError("Unsupported economic command.")


async def run(args: argparse.Namespace) -> None:
    database = Database(
        get_settings().database_url,
    )

    try:
        service = build_economic_governance(
            database,
        )

        await execute(args, service)

    finally:
        await database.close()


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    try:
        asyncio.run(run(args))

    except AIDomainError as exc:
        parser.exit(
            1,
            f"Economic error: {exc}\n",
        )

    except ValidationError:
        parser.exit(
            1,
            "Application configuration is invalid.\n",
        )

    except SQLAlchemyError:
        parser.exit(
            1,
            "Economic database operation failed.\n",
        )

    except KeyboardInterrupt:
        parser.exit(
            130,
            "\nOperation cancelled.\n",
        )


if __name__ == "__main__":
    main()
