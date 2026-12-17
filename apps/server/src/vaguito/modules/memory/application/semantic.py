"""Only classify after local abstention and explicit operator approval."""

from typing import Protocol
from uuid import UUID

from vaguito.modules.memory.domain.entry import MemoryProblem
from vaguito.modules.memory.domain.semantic import decode, instruction_for, validate_source
from vaguito.modules.memory.domain.spanish import Intent, analyze


class Interpreter(Protocol):
    async def classify(self, *, request_id: UUID, content: str, instruction: str) -> str: ...


class SemanticMemory:
    def __init__(self, interpreter: Interpreter) -> None:
        self._interpreter = interpreter

    async def interpret(self, message: str, *, request_id: UUID, approved: bool) -> Intent:
        if approved is not True:
            return Intent()
        if analyze(message) != Intent():
            raise MemoryProblem("La regla local tiene prioridad.")
        validate_source(message)
        response = await self._interpreter.classify(
            request_id=request_id, content=message, instruction=instruction_for(message)
        )
        return decode(message, response)
