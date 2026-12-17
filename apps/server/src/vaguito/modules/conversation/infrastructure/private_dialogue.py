"""Compose all private paths from one trusted profile. No CLI or network entry point."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.application.turn_service import ConversationService, utc_now
from vaguito.modules.conversation.infrastructure.ai_generator import RoutedGenerator
from vaguito.modules.conversation.infrastructure.recovery import SQLAlchemyTurnRecovery
from vaguito.modules.conversation.infrastructure.turn_composition import build_conversation_service
from vaguito.modules.conversation.infrastructure.turn_settings import (
    ConversationSettings,
    effective_context_limits,
)
from vaguito.modules.household.infrastructure.profile import PrivateProfile
from vaguito.modules.memory.application.learning import Learning
from vaguito.modules.memory.application.retrieval import SelectiveTurns, catalog
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MemoryProblem
from vaguito.modules.memory.domain.learning import INSTRUCTION as LEARN
from vaguito.modules.memory.domain.retrieval import INSTRUCTION as SELECT
from vaguito.modules.memory.infrastructure.learning import SQLAlchemyLearnedStore
from vaguito.modules.memory.infrastructure.repository import SQLAlchemyMemoryRepository


@dataclass(frozen=True, slots=True, repr=False)
class PrivateDialogue:
    turns: ConversationService
    memory: MemoryService
    learning: Learning
    recovery: SQLAlchemyTurnRecovery
    _max_bytes: int
    _query_bytes: int

    async def selective(
        self, keys: tuple[str, ...], *, report: Callable[[str], None]
    ) -> SelectiveTurns:
        return SelectiveTurns(
            self.turns,
            self.turns,
            self.memory,
            await catalog(self.memory, keys),
            max_bytes=self._max_bytes,
            query_bytes=self._query_bytes,
            report=report,
        )


def build_private_dialogue(
    profile: PrivateProfile,
    *,
    gateway: RoutedGenerator,
    conversation_settings: ConversationSettings,
    token_settings: TokenEstimationSettings,
    clock: Callable[[], datetime] = utc_now,
) -> PrivateDialogue:
    db = profile.database
    limits = effective_context_limits(conversation_settings, token_settings)

    def budget(instruction: str) -> int:
        size = len(instruction.encode())
        available = min(limits.max_message_bytes, limits.max_total_content_bytes - size)
        if size > limits.max_system_instruction_bytes or available <= 0:
            raise MemoryProblem("Presupuesto insuficiente para la consigna técnica.")
        return available

    turns = build_conversation_service(
        db,
        gateway=gateway,
        profile=profile,
        conversation_settings=conversation_settings,
        token_settings=token_settings,
        clock=clock,
    )
    return PrivateDialogue(
        turns=turns,
        memory=MemoryService(SQLAlchemyMemoryRepository(db, profile=profile), clock=clock),
        learning=Learning(
            turns, SQLAlchemyLearnedStore(db, profile=profile), max_bytes=budget(LEARN), clock=clock
        ),
        recovery=SQLAlchemyTurnRecovery(db, profile=profile, clock=clock),
        _max_bytes=limits.max_message_bytes,
        _query_bytes=budget(SELECT),
    )
