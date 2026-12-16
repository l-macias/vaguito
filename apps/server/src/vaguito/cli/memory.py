"""Manage local memories without invoking a model."""

import argparse
import asyncio
import json
import sys
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MAX_VALUE_BYTES, Entry, MemoryProblem
from vaguito.modules.memory.infrastructure.repository import SQLAlchemyMemoryRepository


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vaguito-memory", description="Memoria personal local")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("add", help="Guardar una línea de stdin.").add_argument("key")
    listing = commands.add_parser("list", help="Listar claves y versiones sin valores.")
    listing.add_argument("--after")
    listing.add_argument("--limit", type=int, default=20)
    for name in ("show", "update", "forget"):
        commands.add_parser(name).add_argument("version", type=UUID)
    commands.add_parser("preview", help="Ver los datos que se adjuntarían al turno.").add_argument(
        "versions", type=UUID, nargs="+"
    )
    return parser


def _value() -> str:
    if sys.stdin.isatty():
        print("Valor (sin contraseñas ni claves de API) > ", end="", file=sys.stderr, flush=True)
    return sys.stdin.readline(MAX_VALUE_BYTES + 2).rstrip("\r\n")


def _metadata(entry: Entry) -> dict[str, str]:
    return dict(key=entry.key, version=str(entry.version), updated_at=entry.updated_at.isoformat())


async def execute(args: argparse.Namespace, service: MemoryService) -> object:
    match args.command:
        case "add":
            return _metadata(await service.remember(args.key, _value()))
        case "update":
            return _metadata(await service.change(args.version, _value()))
        case "list":
            return [_metadata(e) for e in await service.page(after=args.after, limit=args.limit)]
        case "show":
            entry = await service.show(args.version)
            return {**_metadata(entry), "value": entry.value}
        case "preview":
            return {"prefix": await service.prefix(tuple(args.versions))}
        case "forget":
            await service.forget(args.version)
            return {"forgotten": str(args.version)}
        case _:
            raise MemoryProblem("Operación desconocida.")


async def run(args: argparse.Namespace) -> None:
    database = Database(get_settings().database_url)
    try:
        result = await execute(args, MemoryService(SQLAlchemyMemoryRepository(database)))
        print(json.dumps(result, ensure_ascii=False))
    finally:
        await database.close()


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        asyncio.run(run(args))
    except MemoryProblem as exc:
        parser.exit(1, f"{exc}\n")
    except (SQLAlchemyError, ValidationError):
        parser.exit(1, "Revisá la configuración y la migración de memoria.\n")
    except KeyboardInterrupt:
        parser.exit(130, "Interrumpido. Revisá memory list.\n")
    except Exception:
        parser.exit(1, "Falló la operación local. Revisá memory list.\n")


if __name__ == "__main__":
    main()
