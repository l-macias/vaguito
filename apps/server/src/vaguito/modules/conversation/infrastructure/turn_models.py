from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from vaguito.infrastructure.database.base import Base


class ConversationTurnRecord(Base):
    __tablename__ = "conversation_turns"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'completed', 'failed')", name="valid_status"),
        CheckConstraint("updated_at >= created_at", name="valid_timestamps"),
        CheckConstraint(
            "(status = 'completed' AND assistant_message_id IS NOT NULL "
            "AND assistant_message_id <> user_message_id) OR "
            "(status IN ('pending', 'failed') AND assistant_message_id IS NULL)",
            name="valid_completion",
        ),
        Index(
            "ix_conversation_turns_pending",
            "conversation_id",
            unique=True,
            sqlite_where=text("status = 'pending'"),
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    conversation_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("conversations.id"), nullable=False
    )
    user_message_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("conversation_messages.id"), nullable=False, unique=True
    )
    assistant_message_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("conversation_messages.id"), nullable=True, unique=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TurnResolutionRecord(Base):
    __tablename__ = "conversation_turn_resolutions"
    __table_args__ = (
        CheckConstraint(
            "evidence IN ('absent','cancelled','finalized_known','finalized_unknown')",
            name="terminal_evidence",
        ),
    )

    turn_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("conversation_turns.id"), primary_key=True
    )
    evidence: Mapped[str] = mapped_column(String(32), nullable=False)
    resolved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
