"""Atomically store an approved new fact and its evidence identifiers."""

from datetime import datetime
from uuid import UUID, uuid5

from sqlalchemy import DateTime, ForeignKey, Uuid, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from vaguito.infrastructure.database.base import Base
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.conversation.infrastructure.history import History
from vaguito.modules.conversation.infrastructure.models import ConversationMessageRecord as Message
from vaguito.modules.conversation.infrastructure.models import ConversationRecord
from vaguito.modules.conversation.infrastructure.turn_models import ConversationTurnRecord as Turn
from vaguito.modules.household.domain.access import Operation
from vaguito.modules.household.infrastructure.profile import PrivateProfile
from vaguito.modules.memory.domain.entry import Entry, MemoryConflict, MemoryProblem
from vaguito.modules.memory.domain.learning import INSTRUCTION, Source
from vaguito.modules.memory.infrastructure.repository import MemoryRecord


class MemoryOrigin(Base):
    __tablename__ = "memory_origins"
    version: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    source_turn: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("conversation_turns.id"), nullable=False
    )
    review_turn: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("conversation_turns.id"), nullable=False
    )
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SQLAlchemyLearnedStore:
    def __init__(self, db: Database, *, profile: PrivateProfile | None = None) -> None:
        self._history = History(db, profile)

    async def _verify(self, session: AsyncSession, source: Source) -> None:
        found = await session.scalar(
            select(Turn.id)
            .join(Message, Turn.user_message_id == Message.id)
            .where(
                self._history.includes(Turn.conversation_id),
                Turn.id == source.turn_id,
                Turn.conversation_id != uuid5(source.turn_id, "vaguito-isolated-v1"),
                Turn.status == "completed",
                Message.role == "user",
                Message.content == source.text,
                Turn.conversation_id == Message.conversation_id,
            )
        )
        if found is None:
            raise MemoryProblem("No se pudo verificar el origen.")

    async def verify_sources(self, sources: tuple[Source, ...]) -> None:
        async with self._history.session(Operation.LEARN) as session:
            for source in sources:
                await self._verify(session, source)

    async def save_new(self, entry: Entry, source: Source, review: UUID) -> None:
        try:
            async with self._history.session(Operation.LEARN) as session:
                await self._verify(session, source)
                technical = await session.scalar(
                    select(Turn.id)
                    .join(ConversationRecord, ConversationRecord.id == Turn.conversation_id)
                    .where(
                        self._history.includes(Turn.conversation_id),
                        Turn.id == review,
                        Turn.status == "completed",
                        Turn.conversation_id == uuid5(review, "vaguito-isolated-v1"),
                        ConversationRecord.system_instruction == INSTRUCTION,
                    )
                )
                if technical is None or entry.value not in source.text or review == source.turn_id:
                    raise MemoryProblem("No se pudo verificar el origen.")
                profile = self._history.profile
                session.add(
                    MemoryRecord(
                        household_id=profile.boundary.household_id if profile else None,
                        owner_id=profile.boundary.owner_id if profile else None,
                        key=entry.key,
                        version=entry.version,
                        value=entry.value,
                        updated_at=entry.updated_at,
                    )
                )
                session.add(
                    MemoryOrigin(
                        version=entry.version,
                        source_turn=source.turn_id,
                        review_turn=review,
                        approved_at=entry.updated_at,
                    )
                )
                await session.flush()
        except IntegrityError:
            raise MemoryConflict(
                "Conflicto al registrar el recuerdo. Se conservó la memoria previa."
            ) from None
