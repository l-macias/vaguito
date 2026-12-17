"""Interactive conversation with explicit, process-local session consent."""

import argparse
import asyncio
import json
import sys
from collections.abc import Callable
from uuid import uuid4

from vaguito.cli.conversation import configured_service
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import GeminiExecutionSettings
from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.domain.turns import GenerationRejectedError
from vaguito.modules.conversation.infrastructure.turn_settings import (
    ConversationSettings,
    effective_context_limits,
)
from vaguito.modules.memory.application.dialogue import (
    GUIDANCE,
    Dialogue,
    Turns,
    select_profile,
)
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MemoryConflict, MemoryProblem
from vaguito.modules.memory.infrastructure.repository import SQLAlchemyMemoryRepository

HELP = "/nuevo separa el historial · /sinmemoria separa y quita el perfil · /salir termina"


def display(text: str) -> None:
    print(text, flush=True)


async def console(
    turns: Turns,
    memory: MemoryService,
    *,
    keys: tuple[str, ...],
    max_bytes: int,
    ask: Callable[[str], str],
    write: Callable[[str], None],
    limit: int = 20,
) -> None:
    entries = await select_profile(memory, keys)
    write("Charla con proveedor externo. Cada mensaje consume cuota y queda en el historial local.")
    write("Cada turno comparte tu frase, el historial reciente y todos los datos elegidos.")
    write("No ingreses secretos. La charla no modifica recuerdos ni ejecuta acciones.")
    write(f"Máximo de {limit} turnos. Perfil de esta sesión:")
    if not entries:
        write("Sin recuerdos adjuntos.")
    for entry in entries:
        write(f"{entry.key} = {json.dumps(entry.value, ensure_ascii=False)}")
    write(HELP)
    if (await asyncio.to_thread(ask, "Escribí CHARLAR para iniciar > ")).strip() != "CHARLAR":
        write("Cancelado. Sin envíos.")
        return
    session = Dialogue(turns, entries=entries, max_bytes=max_bytes)
    used = 0
    while used < limit:
        message = (await asyncio.to_thread(ask, "Vos > ")).strip()
        if not message:
            continue
        if message == "/salir":
            return
        if message in {"/nuevo", "/sinmemoria"}:
            clear = message == "/sinmemoria"
            session.reset(clear_profile=clear)
            write("Nueva charla sin perfil." if clear else "Nueva charla con la selección actual.")
            continue
        if message.startswith("/") or message.upper() in {
            "CHARLAR",
            "VER",
            "INTERPRETAR",
            "ENVIAR",
        }:
            write(HELP)
            continue
        identity = uuid4()
        write(f"Turno {identity}")
        try:
            result = await session.send(message, identity)
        except MemoryConflict:
            write("Cambió la memoria. Sesión finalizada. Revisá la selección.")
            return
        except MemoryProblem as exc:
            write(str(exc))
            continue
        except GenerationRejectedError:
            write("Generación rechazada. Revisá status y los permisos antes de continuar.")
            return
        used += 1
        reply = result.assistant.content
        safe = "".join(ch if ch.isprintable() or ch == "\n" else " " for ch in reply)
        write("Vaguito > " + safe)
    write("Límite de sesión alcanzado.")


def budget() -> int:
    limits = effective_context_limits(ConversationSettings(), TokenEstimationSettings())
    size = len(GUIDANCE.encode())
    if size > limits.max_system_instruction_bytes or size >= limits.max_total_content_bytes:
        raise MemoryProblem("La instrucción excede el presupuesto de contexto.")
    return min(limits.max_message_bytes, limits.max_total_content_bytes - size)


async def run(keys: tuple[str, ...]) -> None:
    settings = get_settings()
    gemini = GeminiExecutionSettings()
    if not settings.ai_free_only or not gemini.ai_gemini_text_enabled:
        raise MemoryProblem("Se requiere modo gratuito y un proveedor habilitado.")
    db = Database(settings.database_url)
    try:
        turns = configured_service(db, gemini, TokenEstimationSettings(), ConversationSettings())
        await console(
            turns,
            MemoryService(SQLAlchemyMemoryRepository(db)),
            keys=keys,
            max_bytes=budget(),
            ask=input,
            write=display,
        )
    finally:
        await db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Conversación natural con perfil opcional.")
    parser.add_argument("--recuerdo", action="append", default=[], metavar="CLAVE")
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.exit(1, "Se necesita una terminal interactiva.\n")
    try:
        asyncio.run(run(tuple(args.recuerdo)))
    except MemoryProblem as exc:
        parser.exit(1, f"{exc}\n")
    except (Exception, KeyboardInterrupt):
        parser.exit(1, "Sesión detenida. Revisá pending y status antes de reenviar.\n")


if __name__ == "__main__":
    main()
