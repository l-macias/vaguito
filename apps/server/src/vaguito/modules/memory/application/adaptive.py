"""Plan local changes and optional per-turn disclosure without performing inference."""

from dataclasses import dataclass, field
from uuid import UUID

from vaguito.modules.memory.application.service import MemoryService, render_prefix
from vaguito.modules.memory.domain.entry import Entry, MemoryConflict, MemoryProblem
from vaguito.modules.memory.domain.spanish import Candidate, Intent, Topic, analyze


@dataclass(frozen=True, slots=True)
class Proposal:
    candidate: Candidate
    previous: Entry | None

    @property
    def unchanged(self) -> bool:
        if self.previous is None:
            return self.candidate.value is None
        return self.previous.value == self.candidate.value


@dataclass(frozen=True, slots=True)
class Plan:
    changes: tuple[Proposal, ...] = ()
    selected: tuple[Entry, ...] = field(default=(), repr=False)
    missing: tuple[Topic, ...] = ()
    omitted: tuple[Topic, ...] = ()

    @property
    def versions(self) -> tuple[UUID, ...]:
        return tuple(e.version for e in self.selected)


class AdaptiveMemory:
    def __init__(self, memory: MemoryService) -> None:
        self._memory = memory

    async def plan(self, message: str, *, max_content_bytes: int) -> Plan:
        return await self.plan_intent(
            analyze(message), message, max_content_bytes=max_content_bytes
        )

    async def plan_intent(self, intent: Intent, message: str, *, max_content_bytes: int) -> Plan:
        if intent.changes:
            entries = await self._memory.find_keys(tuple(c.topic.key for c in intent.changes))
            old = {entry.key: entry for entry in entries}
            for change in intent.changes:
                if change.expected_value is not None:
                    before = old.get(change.topic.key)
                    if (
                        before is None
                        or before.value.casefold() != change.expected_value.casefold()
                    ):
                        raise MemoryConflict("El dato indicado no coincide. No se borró nada.")
            return Plan(changes=tuple(Proposal(c, old.get(c.topic.key)) for c in intent.changes))
        available = max_content_bytes - len(message.encode("utf-8"))
        if available < 0:
            raise MemoryProblem("El mensaje supera el presupuesto de contexto.")
        ranked = intent.relevant + intent.related
        records = await self._memory.find_keys(tuple(t.key for t in ranked))
        current = {item.key: item for item in records}
        chosen: list[Entry] = []
        missing: list[Topic] = []
        omitted: list[Topic] = []
        for topic in ranked:
            entry = current.get(topic.key)
            if entry is None:
                missing.append(topic)
            elif len(render_prefix((*chosen, entry)).encode("utf-8")) > available:
                omitted.append(topic)
            else:
                chosen.append(entry)
        return Plan(selected=tuple(chosen), missing=tuple(missing), omitted=tuple(omitted))

    async def apply(self, proposal: Proposal, *, confirmed: bool) -> bool:
        if confirmed is not True or proposal.unchanged:
            return False
        previous = proposal.previous
        key = proposal.candidate.topic.key
        value = proposal.candidate.value
        if previous is not None and previous.key != key:
            raise MemoryProblem("La clave de la propuesta cambió.")
        if previous is None:
            if value is None:
                return False
            await self._memory.remember(key, value)
        elif value is None:
            await self._memory.forget(previous.version)
        else:
            await self._memory.change(previous.version, value)
        return True
