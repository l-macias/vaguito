import argparse
import asyncio
import json
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.recovery_schemas import (
    RecoveryResultOutput,
    ReservationRecordOutput,
)
from vaguito.modules.ai.application.reservation_recovery import (
    ReservationRecoveryService,
)
from vaguito.modules.ai.domain.economics import ReservationStatus
from vaguito.modules.ai.domain.exceptions import AIDomainError
from vaguito.modules.ai.domain.recovery import RecoveryCommand
from vaguito.modules.ai.infrastructure.repositories.recovery import (
    SQLAlchemyReservationRecoveryRepository,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vaguito-recovery",
        description="Vaguito reservation recovery administration.",
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    list_parser = commands.add_parser(
        "list",
        help="Inspect usage reservations.",
    )

    list_parser.add_argument(
        "--provider",
        required=True,
    )

    list_parser.add_argument(
        "--status",
        type=ReservationStatus,
        choices=list(ReservationStatus),
    )

    list_parser.add_argument(
        "--limit",
        type=int,
        default=50,
    )

    show_parser = commands.add_parser(
        "show",
        help="Inspect a specific reservation.",
    )

    show_parser.add_argument(
        "--provider",
        required=True,
    )

    show_parser.add_argument(
        "--reservation",
        type=UUID,
        required=True,
    )

    recover_parser = commands.add_parser(
        "recover",
        help="Recover an abandoned reservation.",
    )

    recover_parser.add_argument(
        "--provider",
        required=True,
    )

    recover_parser.add_argument(
        "--reservation",
        type=UUID,
        required=True,
    )

    recover_parser.add_argument(
        "--minimum-age-seconds",
        type=int,
        required=True,
    )

    recover_parser.add_argument(
        "--reference",
        required=True,
        help="Non-sensitive administrative recovery reason.",
    )

    recover_parser.add_argument(
        "--confirm-offline",
        action="store_true",
        help="Confirm that all inference processes are stopped.",
    )

    return parser


async def execute(
    args: argparse.Namespace,
    service: ReservationRecoveryService,
) -> None:
    match str(args.command):
        case "list":
            records = await service.list_records(
                provider_slug=str(args.provider),
                status=(ReservationStatus(str(args.status)) if args.status is not None else None),
                limit=int(args.limit),
            )

            print(
                json.dumps(
                    [
                        ReservationRecordOutput.model_validate(
                            record,
                        ).model_dump(mode="json")
                        for record in records
                    ],
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                )
            )

        case "show":
            record = await service.get_record(
                provider_slug=str(args.provider),
                reservation_id=UUID(
                    str(args.reservation),
                ),
            )

            print(
                ReservationRecordOutput.model_validate(
                    record,
                ).model_dump_json(indent=2)
            )

        case "recover":
            result = await service.recover(
                RecoveryCommand(
                    provider_slug=str(args.provider),
                    reservation_id=UUID(
                        str(args.reservation),
                    ),
                    minimum_age_seconds=int(
                        args.minimum_age_seconds,
                    ),
                    reference=str(args.reference),
                    confirm_offline=bool(
                        args.confirm_offline,
                    ),
                )
            )

            print(
                RecoveryResultOutput.model_validate(
                    result,
                ).model_dump_json(indent=2)
            )

        case _:
            raise ValueError("Unsupported recovery command.")


async def run(
    args: argparse.Namespace,
) -> None:
    database = Database(
        get_settings().database_url,
    )

    try:
        repository = SQLAlchemyReservationRecoveryRepository(
            database,
        )

        service = ReservationRecoveryService(
            repository,
        )

        await execute(
            args,
            service,
        )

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
            f"Recovery error: {exc}\n",
        )

    except ValidationError:
        parser.exit(
            1,
            "Recovery configuration or output is invalid.\n",
        )

    except SQLAlchemyError:
        parser.exit(
            1,
            "Recovery database operation failed.\n",
        )

    except KeyboardInterrupt:
        parser.exit(
            130,
            "\nOperation cancelled.\n",
        )


if __name__ == "__main__":
    main()
