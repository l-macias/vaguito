"""Interactive single-user console. Local until explicitly configured and approved."""

import argparse
import asyncio
import json
import sys
from collections.abc import Callable
from uuid import UUID, uuid4

from vaguito.cli.conversation import configured_service
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import GeminiExecutionSettings
from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.application.turn_service import ConversationService
from vaguito.modules.conversation.domain.turns import GenerationRejectedError, TurnCommand
from vaguito.modules.conversation.infrastructure.turn_settings import (
    ConversationSettings,
    effective_context_limits,
)
from vaguito.modules.memory.application.adaptive import AdaptiveMemory, Plan, Proposal
from vaguito.modules.memory.application.semantic import SemanticMemory
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MemoryProblem
from vaguito.modules.memory.domain.semantic import proposed_topic, validate_source
from vaguito.modules.memory.domain.spanish import TOPICS, normalize
from vaguito.modules.memory.infrastructure.interpreter import GovernedInterpreter
from vaguito.modules.memory.infrastructure.repository import SQLAlchemyMemoryRepository

HELP = """Escribí una frase por línea. Ejemplos
  Me llamo Lucas
  Mi color favorito es el verde
  ¿Cómo me llamo y cuál es mi color favorito?
  Ahora mi color favorito es azul
  Olvidá mi color favorito
/ayuda   /nuevo (separar historial)   /salir
No ingreses contraseñas ni secretos. Las correcciones y el olvido son locales."""
LABELS = {topic.key: topic.label for topic in TOPICS}


def quoted(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def describe(proposal: Proposal) -> str:
    label = proposal.candidate.topic.label.lower()
    value = proposal.candidate.value
    old = proposal.previous
    if old is None:
        return f"Guardar {label} como {quoted(value or '')}."
    if value is None:
        return f"Olvidar {label} ({quoted(old.value)})."
    return f"Cambiar {label} de {quoted(old.value)} a {quoted(value)}."


class Chat:
    def __init__(
        self,
        *,
        memory: AdaptiveMemory,
        service: ConversationService | None,
        max_content_bytes: int,
        ask: Callable[[str], str],
        write: Callable[[str], None],
        semantic: SemanticMemory | None = None,
    ) -> None:
        if service is not None and semantic is not None:
            raise MemoryProblem("Elegí un solo modo de envío.")
        self.semantic = semantic
        self.memory = memory
        self.service = service
        self.max_content_bytes = max_content_bytes
        self.ask = ask
        self.write = write
        self.conversation_id: UUID | None = None

    async def _interpret(self, message: str, semantic: SemanticMemory) -> Plan | None:
        validate_source(message)
        self.write(
            "Sin coincidencia local. Se enviaría solo esta frase con la consigna de clasificación."
        )
        self.write(quoted(message))
        self.write(
            "Consume cuota. La frase y la respuesta técnica quedan en un historial separado."
        )
        answer = await asyncio.to_thread(self.ask, "Escribí INTERPRETAR para autorizar > ")
        if answer.strip() != "INTERPRETAR":
            self.write("Interpretación cancelada.")
            return None
        request_id = uuid4()
        self.write(f"Turno de interpretación {request_id}")
        intent = await semantic.interpret(message, request_id=request_id, approved=True)
        topic = proposed_topic(intent)
        if topic is None:
            self.write("No identifiqué un dato personal. No se hicieron cambios.")
            return None
        self.write("Tema sugerido por IA: " + topic.label)
        reply = await asyncio.to_thread(self.ask, "Escribí VER para revisar el dato en esta PC > ")
        if reply.strip() != "VER":
            self.write("Consulta cancelada.")
            return None
        return await self.memory.plan_intent(
            intent, message, max_content_bytes=self.max_content_bytes
        )

    async def process(self, message: str) -> None:
        if message.strip().upper() in {"INTERPRETAR", "VER", "ENVIAR"}:
            self.write("Esa confirmación se usa solo cuando se solicita. Escribí tu pregunta.")
            return
        if message == "/nuevo":
            self.conversation_id = None
            self.write("Historial separado. Se conservan los recuerdos locales.")
            return
        if message.startswith("/"):
            self.write(HELP)
            return
        plan = await self.memory.plan(message, max_content_bytes=self.max_content_bytes)
        if plan == Plan() and self.semantic is not None:
            interpreted = await self._interpret(message, self.semantic)
            if interpreted is None:
                return
            plan = interpreted
        if plan.changes:
            for proposal in plan.changes:
                if proposal.unchanged:
                    self.write(proposal.candidate.topic.label + " sin cambios.")
                    continue
                answer = await asyncio.to_thread(
                    self.ask, describe(proposal) + " ¿Confirmás? [s/sí/N] "
                )
                if await self.memory.apply(
                    proposal, confirmed=normalize(answer.strip()) in {"si", "s"}
                ):
                    if self.conversation_id is not None:
                        self.write("El próximo envío empezará sin historial previo.")
                    self.conversation_id = None
                    self.write(
                        "Recuerdo eliminado."
                        if proposal.candidate.value is None
                        else "Recuerdo guardado."
                    )
                else:
                    self.write("Cancelado.")
            return
        for entry in plan.selected:
            label = LABELS[entry.key]
            if self.service is None:
                phrase = {
                    "nombre": "Te llamás",
                    "nombre_asistente": "Me llamo",
                    "ciudad": "Vivís en",
                    "mascota": "Tu mascota se llama",
                }.get(entry.key, f"{label} es")
                self.write(f"{phrase} {quoted(entry.value)}.")
            else:
                self.write(f"{label} = {quoted(entry.value)}")
        for topic in plan.missing:
            self.write(f"Todavía no tengo registrado este dato ({topic.label.lower()}).")
        for topic in plan.omitted:
            self.write(f"{topic.label} fuera del presupuesto.")
        if self.service is None:
            if not (plan.selected or plan.missing or plan.omitted):
                self.write("Sin coincidencias locales. Usá /ayuda para ver ejemplos.")
            return
        if plan.omitted:
            self.write("No se envió nada. Probá una pregunta más breve.")
            return
        self.write("Mensaje al proveedor " + quoted(message))
        self.write(
            "Se adjuntan los valores mostrados y el historial reciente de esta sesión."
            if self.conversation_id
            else "Se adjuntan los valores mostrados. Sin historial previo."
        )
        if (
            await asyncio.to_thread(self.ask, "Escribí ENVIAR para autorizar este turno > ")
        ).strip() != "ENVIAR":
            self.write("Envío cancelado.")
            return
        if self.conversation_id is None:
            self.conversation_id = (await self.service.create()).id
            self.write(f"Conversación {self.conversation_id}")
        command = TurnCommand(
            conversation_id=self.conversation_id,
            request_id=uuid4(),
            content=message,
            memory_versions=plan.versions,
        )
        self.write(f"Turno {command.request_id}")
        result = await self.service.submit(command)
        self.write("Vaguito > " + quoted(result.assistant.content))


def display(line: str) -> None:
    print(line, flush=True)


async def run(online: bool, semantic: bool = False) -> None:
    db = Database(get_settings().database_url)
    try:
        settings = ConversationSettings()
        tokens = TokenEstimationSettings()
        limits = effective_context_limits(settings, tokens)
        service = None
        if online or semantic:
            gemini = GeminiExecutionSettings()
            if not get_settings().ai_free_only or not gemini.ai_gemini_text_enabled:
                raise MemoryProblem(
                    "Envío deshabilitado. Usá el modo local o revisá la configuración gratuita."
                )
            service = configured_service(db, gemini, tokens, settings)
        chat = Chat(
            memory=AdaptiveMemory(MemoryService(SQLAlchemyMemoryRepository(db))),
            service=service if online else None,
            semantic=SemanticMemory(GovernedInterpreter(service)) if semantic and service else None,
            max_content_bytes=min(limits.max_message_bytes, limits.max_total_content_bytes),
            ask=input,
            write=display,
        )
        if semantic:
            display("Modo híbrido. Solo se ofrece interpretar frases sin coincidencia local.")
        elif online:
            display("Modo con proveedor y confirmación por turno.")
        else:
            display("Modo local. Sin proveedor.")
        display(HELP)
        while True:
            message = (await asyncio.to_thread(input, "Vos > ")).strip()
            if message == "/salir":
                break
            if not message:
                continue
            try:
                await chat.process(message)
            except MemoryProblem as error:
                display(str(error))
            except GenerationRejectedError:
                display(
                    "Sin modelo elegible o ejecución rechazada. Revisá configuración y permisos."
                )
    finally:
        await db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Chat local con memoria asistida.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--semantic", action="store_true", help="Interpretar frases desconocidas con aprobación."
    )
    modes.add_argument("--online", action="store_true", help="Permitir envíos con confirmación.")
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.exit(1, "Se necesita una terminal interactiva. En Git Bash probá winpty.\n")
    try:
        asyncio.run(run(args.online, args.semantic))
    except MemoryProblem as error:
        parser.exit(1, f"{error}\n")
    except (KeyboardInterrupt, EOFError):
        parser.exit(130, "Sesión interrumpida. Revisá pending antes de reenviar.\n")
    except Exception:
        parser.exit(1, "Operación detenida. Revisá configuración, status y pending. No reenvíes.\n")


if __name__ == "__main__":
    main()
