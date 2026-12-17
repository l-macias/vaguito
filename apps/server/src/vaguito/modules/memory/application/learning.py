"""One explicit review batch from completed messages in the current session."""

from collections.abc import Callable
from datetime import datetime
from typing import Protocol
from uuid import UUID

from vaguito.modules.conversation.domain.turns import TurnResult, TurnStatus
from vaguito.modules.memory.application.service import utc_now
from vaguito.modules.memory.domain.entry import Entry, MemoryProblem
from vaguito.modules.memory.domain.learning import (
    INSTRUCTION,
    Source,
    Suggestion,
    decode_suggestions,
    eligible,
    payload,
    retracts,
)


class IsolatedTurns(Protocol):
    async def submit_isolated(
        self, *, request_id: UUID, content: str, system_instruction: str
    ) -> TurnResult: ...


class LearnedStore(Protocol):
    async def verify_sources(self, sources: tuple[Source, ...]) -> None: ...
    async def save_new(self, entry: Entry, source: Source, review: UUID) -> None: ...


class Learning:
    def __init__(
        self,
        turns: IsolatedTurns,
        store: LearnedStore,
        *,
        max_bytes: int,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._turns = turns
        self._store = store
        self._clock = clock
        self._max_bytes = max_bytes
        self.clear()

    def clear(self) -> None:
        self._sources: list[Source] = []
        self._pending: tuple[Suggestion, ...] = ()
        self._review: UUID | None = None

    def observe(self, result: TurnResult, text: str) -> bool:
        if result.turn.status != TurnStatus.COMPLETED:
            return False
        if self._sources and retracts(text):
            self.clear()
            return True
        if eligible(text):
            self._sources.append(Source(result.turn.id, text))
        return False

    @property
    def sources(self) -> tuple[Source, ...]:
        return tuple(self._sources)

    async def extract(self, request_id: UUID, *, approved: bool) -> tuple[Suggestion, ...]:
        if approved is not True or not self._sources:
            return ()
        sources = self.sources
        body = payload(sources)
        if len(body.encode()) > self._max_bytes:
            raise MemoryProblem("La selección supera el límite de revisión. Sin envío.")
        self.clear()
        await self._store.verify_sources(sources)
        result = await self._turns.submit_isolated(
            request_id=request_id, content=body, system_instruction=INSTRUCTION
        )
        if result.turn.id != request_id or result.turn.status != TurnStatus.COMPLETED:
            raise MemoryProblem("Revisión incompleta.")
        await self._store.verify_sources(sources)
        self._pending = decode_suggestions(sources, result.assistant.content)
        self._review = request_id
        return self._pending

    async def decide(self, proposal: Suggestion, *, confirmed: bool) -> Entry | None:
        if self._review is None or proposal not in self._pending:
            raise MemoryProblem("Propuesta caducada.")
        self._pending = tuple(p for p in self._pending if p != proposal)
        if confirmed is not True:
            return None
        entry = Entry(key=proposal.key, value=proposal.value, updated_at=self._clock())
        try:
            await self._store.save_new(entry, proposal.source, self._review)
        except Exception:
            self.clear()
            raise
        return entry
