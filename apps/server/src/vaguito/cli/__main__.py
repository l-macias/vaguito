import argparse
import asyncio

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from vaguito.cli.capability_commands import (
    CAPABILITY_COMMANDS,
    execute_capability_command,
)
from vaguito.cli.commands import (
    build_parser,
    execute_command,
)
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.exceptions import AIDomainError
from vaguito.modules.ai.infrastructure.composition import (
    build_capability_governance,
    build_catalog_admin,
)


async def run(args: argparse.Namespace) -> None:
    settings = get_settings()

    database = Database(settings.database_url)

    try:
        if str(args.command) in CAPABILITY_COMMANDS:
            governance = build_capability_governance(
                database,
            )

            await execute_capability_command(
                args,
                governance,
            )

        else:
            admin = build_catalog_admin(
                database,
                settings,
            )

            await execute_command(
                args,
                admin,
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
            f"Catalog error: {exc}\n",
        )

    except ValidationError:
        parser.exit(
            1,
            "Application configuration or output is invalid.\n",
        )

    except SQLAlchemyError:
        parser.exit(
            1,
            "Database operation failed. Verify the connection and migration status.\n",
        )

    except KeyboardInterrupt:
        parser.exit(
            130,
            "\nOperation cancelled.\n",
        )


if __name__ == "__main__":
    main()
