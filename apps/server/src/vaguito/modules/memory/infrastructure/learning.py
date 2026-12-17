"""Atomically store an approved new fact and its evidence identifiers."""

from datetime import datetime
from uuid import UUID, uuid5

from sqlalchemy import DateTime, ForeignKey, Uuid, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from vaguito.infrastructure.database.base import Base
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.conversation.infrastructure.models import ConversationMessageRecord as Message
from vaguito.modules.conversation.infrastructure.turn_models import ConversationTurnRecord as Turn
from vaguito.modules.memory.domain.entry import Entry, MemoryConflict, MemoryProblem
from vaguito.modules.memory.domain.learning import Source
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
    def __init__(self, db: Database) -> None:
        self._db = db

    async def save_new(self, entry: Entry, source: Source, review: UUID) -> None:
        try:
            async with self._db.session() as session, session.begin():
                text = await session.scalar(
                    select(Message.content)
                    .join(Turn, Turn.user_message_id == Message.id)
                    .where(
                        Turn.id == source.turn_id,
                        Turn.status == "completed",
                        Message.role == "user",
                        Turn.conversation_id == Message.conversation_id,
                    )
                )
                technical = await session.get(Turn, review)
                if (
                    text != source.text
                    or entry.value not in source.text
                    or technical is None
                    or technical.status != "completed"
                    or technical.conversation_id != uuid5(review, "vaguito-isolated-v1")
                    or review == source.turn_id
                ):
                    raise MemoryProblem("No se pudo verificar el origen.")
                session.add(
                    MemoryRecord(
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
