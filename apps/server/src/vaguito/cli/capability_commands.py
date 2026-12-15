import argparse
import json
from collections.abc import Callable
from datetime import datetime
from typing import cast

from vaguito.modules.ai.application.capability_governance import (
    CapabilityGovernanceService,
)
from vaguito.modules.ai.application.capability_schemas import (
    CapabilityEvidenceOutput,
    CapabilityReportOutput,
)
from vaguito.modules.ai.domain.enums import ModelCapability

CAPABILITY_COMMANDS = frozenset(
    {
        "capability-report",
        "capability-attest",
        "capability-revoke",
        "capability-history",
    }
)


def aware_datetime(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Expected an ISO 8601 datetime with timezone.") from None

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("Datetime must include timezone information.")

    return parsed


def register_capability_commands(
    add_parser: Callable[[str], argparse.ArgumentParser],
) -> None:
    for command in sorted(CAPABILITY_COMMANDS):
        parser = add_parser(command)

        parser.add_argument(
            "--provider",
            required=True,
        )

        parser.add_argument(
            "--model",
            required=True,
        )

        if command in (
            "capability-attest",
            "capability-revoke",
        ):
            parser.add_argument(
                "--capability",
                type=ModelCapability,
                choices=list(ModelCapability),
                required=True,
            )

            parser.add_argument(
                "--reference",
                required=True,
            )

        if command == "capability-attest":
            parser.add_argument(
                "--observed-at",
                type=aware_datetime,
                required=True,
            )

            parser.add_argument(
                "--expires-at",
                type=aware_datetime,
                required=True,
            )

        if command == "capability-history":
            parser.add_argument(
                "--limit",
                type=int,
                default=50,
            )


async def execute_capability_command(
    args: argparse.Namespace,
    service: CapabilityGovernanceService,
) -> None:
    command = str(args.command)
    provider_slug = str(args.provider)
    external_id = str(args.model)

    match command:
        case "capability-report":
            report = await service.report(
                provider_slug,
                external_id,
            )

            print(
                CapabilityReportOutput.model_validate(
                    report,
                ).model_dump_json(indent=2)
            )

        case "capability-attest":
            evidence = await service.attest(
                provider_slug=provider_slug,
                external_id=external_id,
                capability=ModelCapability(
                    str(args.capability),
                ),
                reference=str(args.reference),
                observed_at=cast(
                    datetime,
                    args.observed_at,
                ),
                expires_at=cast(
                    datetime,
                    args.expires_at,
                ),
            )

            print(
                CapabilityEvidenceOutput.model_validate(
                    evidence,
                ).model_dump_json(indent=2)
            )

        case "capability-revoke":
            evidence = await service.revoke(
                provider_slug=provider_slug,
                external_id=external_id,
                capability=ModelCapability(
                    str(args.capability),
                ),
                reference=str(args.reference),
            )

            print(
                CapabilityEvidenceOutput.model_validate(
                    evidence,
                ).model_dump_json(indent=2)
            )

        case "capability-history":
            events = await service.history(
                provider_slug,
                external_id,
                int(args.limit),
            )

            print(
                json.dumps(
                    [
                        CapabilityEvidenceOutput.model_validate(
                            event,
                        ).model_dump(mode="json")
                        for event in events
                    ],
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                )
            )

        case _:
            raise ValueError("Unsupported capability command.")
