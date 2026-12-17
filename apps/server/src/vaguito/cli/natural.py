"""Interactive conversation with explicit, process-local session consent."""

import argparse
import asyncio
import json
import sys
from collections.abc import Callable
from uuid import uuid4

from vaguito.cli.conversation import configured_service
from vaguito.cli.learning import build_learning, review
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
from vaguito.modules.memory.application.learning import IsolatedTurns, Learning
from vaguito.modules.memory.application.retrieval import SelectiveTurns, catalog
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MemoryConflict, MemoryProblem
from vaguito.modules.memory.domain.retrieval import INSTRUCTION as SELECT_PROMPT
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
    learning: Learning | None = None,
    selector: IsolatedTurns | None = None,
) -> None:
    entries = await (catalog(memory, keys) if selector else select_profile(memory, keys))
    write("Charla con proveedor externo. Cada mensaje consume cuota y queda en el historial local.")
    if selector and entries:
        write(
            "Automático. Hasta dos consultas por mensaje. La primera recibe tu frase y las claves."
        )
        write("La segunda usa tu frase, historial reciente y hasta tres valores de la lista.")
        write("Ambas se registran. El historial puede repetir datos anteriores.")
        write("CHARLAR permite compartir cualquier dato mostrado si se selecciona.")
    else:
        write("Cada turno comparte tu frase, el historial reciente y todos los datos elegidos.")
    write("No ingreses secretos. La charla no ejecuta acciones.")
    if learning is not None:
        write("/revisar propone recuerdos · /descartar vacía frases pendientes.")
        write("Solo GUARDAR durante la revisión agrega un recuerdo. /salir descarta pendientes.")
    else:
        write("La charla no modifica recuerdos.")
    write(f"Máximo de {limit} turnos. Perfil de esta sesión:")
    if not entries:
        write("Sin recuerdos adjuntos.")
    for entry in entries:
        write(f"{entry.key} = {json.dumps(entry.value, ensure_ascii=False)}")
    write(HELP)
    if (await asyncio.to_thread(ask, "Escribí CHARLAR para iniciar > ")).strip() != "CHARLAR":
        write("Cancelado. Sin envíos.")
        return
    if selector and entries:
        filtered = SelectiveTurns(
            turns,
            selector,
            memory,
            entries,
            max_bytes=max_bytes,
            query_bytes=budget(SELECT_PROMPT),
            report=write,
        )
        session = Dialogue(filtered, entries=(), max_bytes=max_bytes)
    else:
        session = Dialogue(turns, entries=entries, max_bytes=max_bytes)
    used = 0
    while used <= limit:
        message = (await asyncio.to_thread(ask, "Vos > ")).strip()
        if not message:
            continue
        if message == "/salir":
            if learning:
                learning.clear()
            return
        if learning and message == "/descartar":
            learning.clear()
            write("Selección vaciada. El historial se conserva.")
            continue
        if learning and message == "/revisar":
            try:
                await review(learning, memory, ask, write)
            except MemoryProblem as exc:
                write(str(exc))
            except GenerationRejectedError:
                write("Revisión rechazada. Sin reintento.")
                return
            continue
        if used >= limit:
            write("Límite de charla alcanzado. Usá /revisar o /salir.")
            continue
        if message in {"/nuevo", "/sinmemoria"}:
            clear = message == "/sinmemoria"
            if learning:
                learning.clear()
            if clear:
                session = Dialogue(turns, entries=(), max_bytes=max_bytes)
            else:
                session.reset()
            write("Nueva charla sin perfil." if clear else "Nueva charla con la selección actual.")
            continue
        if message.startswith("/") or message.upper() in {
            "ANALIZAR",
            "GUARDAR",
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
        if learning and learning.observe(result, message):
            write("Posible corrección. Descarté las frases pendientes de revisión.")
        used += 1
        reply = result.assistant.content
        safe = "".join(ch if ch.isprintable() or ch == "\n" else " " for ch in reply)
        write("Vaguito > " + safe)
        if used == limit:
            if not learning:
                write("Límite de sesión alcanzado.")
                return
            write("Límite de charla alcanzado. Usá /revisar o /salir.")


def budget(instruction: str = GUIDANCE) -> int:
    limits = effective_context_limits(ConversationSettings(), TokenEstimationSettings())
    size = len(instruction.encode())
    if size > limits.max_system_instruction_bytes or size >= limits.max_total_content_bytes:
        raise MemoryProblem("La instrucción excede el presupuesto de contexto.")
    return min(limits.max_message_bytes, limits.max_total_content_bytes - size)


async def run(keys: tuple[str, ...], *, learn: bool = False, auto: bool = False) -> None:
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
            selector=turns if auto else None,
            learning=build_learning(db, turns) if learn else None,
        )
    finally:
        await db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Conversación natural con perfil opcional.")
    parser.add_argument("--recuerdo", action="append", default=[], metavar="CLAVE")
    parser.add_argument(
        "--aprender", action="store_true", help="Permitir /revisar con autorización."
    )
    parser.add_argument(
        "--auto", action="store_true", help="Elegir recuerdos por turno sobre el catálogo aprobado."
    )
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.exit(1, "Se necesita una terminal interactiva.\n")
    try:
        asyncio.run(run(tuple(args.recuerdo), learn=args.aprender, auto=args.auto))
    except MemoryProblem as exc:
        parser.exit(1, f"{exc}\n")
    except (Exception, KeyboardInterrupt):
        parser.exit(1, "Sesión detenida. Revisá pending y status antes de reenviar.\n")


if __name__ == "__main__":
    main()
