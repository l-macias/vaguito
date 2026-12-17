"""Explicit local decisions for optional extraction in natural chat."""

import asyncio
import json
from collections.abc import Callable
from uuid import uuid4

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.infrastructure.turn_settings import (
    ConversationSettings,
    effective_context_limits,
)
from vaguito.modules.memory.application.learning import IsolatedTurns, Learning
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MemoryConflict, MemoryProblem
from vaguito.modules.memory.domain.learning import INSTRUCTION
from vaguito.modules.memory.infrastructure.learning import SQLAlchemyLearnedStore


def build_learning(db: Database, turns: IsolatedTurns) -> Learning:
    limits = effective_context_limits(ConversationSettings(), TokenEstimationSettings())
    size = len(INSTRUCTION.encode())
    if size > limits.max_system_instruction_bytes or size >= limits.max_total_content_bytes:
        raise MemoryProblem("La consigna de revisión supera los límites.")
    return Learning(
        turns,
        SQLAlchemyLearnedStore(db),
        max_bytes=min(limits.max_message_bytes, limits.max_total_content_bytes - size),
    )


async def review(
    learning: Learning,
    memory: MemoryService,
    ask: Callable[[str], str],
    write: Callable[[str], None],
) -> None:
    if not learning.sources:
        write("No hay frases candidatas. Sin envío.")
        return
    write("Una consulta adicional. Estas frases y la respuesta quedan en el historial técnico.")
    for i, source in enumerate(learning.sources, 1):
        write(f"{i}. " + json.dumps(source.text, ensure_ascii=False))
    if (await asyncio.to_thread(ask, "Escribí ANALIZAR para enviarlas > ")).strip() != "ANALIZAR":
        write("Sin envío. Usá /descartar para vaciar la selección.")
        return
    identity = uuid4()
    write(f"Turno de revisión {identity}")
    proposals = await learning.extract(identity, approved=True)
    if not proposals:
        write("Sin sugerencias. Ningún recuerdo nuevo.")
        return
    for proposal in proposals:
        if await memory.find_keys((proposal.key,)):
            write(f"{proposal.key} ya existe. Se mantiene el valor actual.")
            await learning.decide(proposal, confirmed=False)
            continue
        write("Tu frase original: " + json.dumps(proposal.source.text, ensure_ascii=False))
        write(f"Propuesta {proposal.key} = " + json.dumps(proposal.value, ensure_ascii=False))
        answer = await asyncio.to_thread(ask, "Escribí GUARDAR para aceptar o Enter para omitir > ")
        try:
            saved = await learning.decide(proposal, confirmed=answer.strip() == "GUARDAR")
        except MemoryConflict as exc:
            write(str(exc))
            continue
        write(
            "Omitido."
            if saved is None
            else f"Guardado localmente. Para otra sesión usá --recuerdo {saved.key}"
        )
