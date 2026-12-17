"""Wrap one governed dialogue without letting the selector write or access values."""

from collections.abc import Callable
from dataclasses import replace
from uuid import uuid5

from vaguito.modules.conversation.domain.entities import Conversation
from vaguito.modules.conversation.domain.turns import TurnCommand, TurnResult, TurnStatus
from vaguito.modules.memory.application.dialogue import Turns, select_profile
from vaguito.modules.memory.application.learning import IsolatedTurns
from vaguito.modules.memory.application.service import MemoryService, render_prefix
from vaguito.modules.memory.domain.entry import MAX_SELECTION, Entry, MemoryConflict, MemoryProblem
from vaguito.modules.memory.domain.retrieval import INSTRUCTION, MAX_CATALOG, positions, query
from vaguito.modules.memory.domain.spanish import check_privacy


async def catalog(memory: MemoryService, keys: tuple[str, ...]) -> tuple[Entry, ...]:
    entries = (
        await select_profile(memory, keys) if keys else await memory.page(limit=MAX_CATALOG + 1)
    )
    if len(entries) > MAX_CATALOG:
        raise MemoryProblem("Más de 32 recuerdos. Acotá el catálogo mediante --recuerdo.")
    for entry in entries:
        check_privacy(entry.key.replace("_", " "))
        check_privacy(entry.value)
    return entries


class SelectiveTurns:
    def __init__(
        self,
        turns: Turns,
        selector: IsolatedTurns,
        memory: MemoryService,
        entries: tuple[Entry, ...],
        *,
        max_bytes: int,
        query_bytes: int,
        report: Callable[[str], None],
    ) -> None:
        self._turns = turns
        self._selector = selector
        self._memory = memory
        self._entries = entries
        self._max_bytes = max_bytes
        self._query_bytes = query_bytes
        self._report = report

    async def create(self, *, system_instruction: str | None = None) -> Conversation:
        return await self._turns.create(system_instruction=system_instruction)

    async def submit(self, command: TurnCommand) -> TurnResult:
        if command.memory_versions:
            raise MemoryProblem("La selección automática no admite versiones precargadas.")
        if not self._entries:
            return await self._turns.submit(command)
        check_privacy(command.content, dialogue=True)
        keys = tuple(entry.key for entry in self._entries)
        body = query(keys, command.content)
        if len(body.encode()) > self._query_bytes:
            raise MemoryProblem("El mensaje y las claves exceden el límite. Probá /sinmemoria.")
        for start in range(0, len(keys), MAX_SELECTION):
            current = await self._memory.find_keys(keys[start : start + MAX_SELECTION])
            if {e.version for e in current} != {
                e.version for e in self._entries[start : start + MAX_SELECTION]
            }:
                raise MemoryConflict("Cambió el catálogo aprobado.")
        identity = uuid5(command.request_id, "vaguito-memory-selection-v1")
        self._report(f"Selección {identity}")
        result = await self._selector.submit_isolated(
            request_id=identity, content=body, system_instruction=INSTRUCTION
        )
        if result.turn.id != identity or result.turn.status != TurnStatus.COMPLETED:
            raise MemoryProblem("Selección incompleta. Sin respuesta de charla.")
        try:
            indexes = positions(result.assistant.content, len(keys))
        except MemoryProblem:
            self._report("Selección inválida. Respondo sin adjuntar recuerdos.")
            indexes = ()
        chosen = tuple(self._entries[i] for i in indexes)
        if len((render_prefix(chosen) + command.content).encode()) > self._max_bytes:
            self._report("Selección demasiado grande. Respondo sin adjuntar recuerdos.")
            chosen = ()
        response = await self._turns.submit(
            replace(command, memory_versions=tuple(e.version for e in chosen))
        )
        self._report("Memoria adjunta: " + (", ".join(e.key for e in chosen) or "ninguna"))
        return response
