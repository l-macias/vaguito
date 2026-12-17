"""An absent ownership row denotes operator history. Private claims are immutable."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import ColumnElement, ForeignKey, Uuid, exists, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute, Mapped, mapped_column

from vaguito.infrastructure.database.base import Base
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.conversation.infrastructure.models import ConversationRecord
from vaguito.modules.household.domain.access import Operation
from vaguito.modules.household.infrastructure.models import MembershipRecord
from vaguito.modules.household.infrastructure.profile import PrivateProfile


class ConversationOwner(Base):
    __tablename__ = "conversation_owners"
    conversation_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey(ConversationRecord.id), primary_key=True
    )
    membership_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey(MembershipRecord.id))
    session_id: Mapped[UUID] = mapped_column(Uuid)


class History:
    def __init__(self, database: Database, profile: PrivateProfile | None) -> None:
        if profile is not None and profile.database is not database:
            raise ValueError("Wrong profile database.")
        self.database = database
        self.profile = profile

    def includes(
        self, column: InstrumentedAttribute[UUID], *, recovery: bool = False
    ) -> ColumnElement[bool]:
        owner = exists().where(ConversationOwner.conversation_id == column)
        if self.profile is None:
            return ~owner
        own = owner.where(ConversationOwner.membership_id == self.profile.membership_id)
        return (
            own if recovery else own.where(ConversationOwner.session_id == self.profile.session_id)
        )

    def attach(self, session: AsyncSession, conversation_id: UUID) -> None:
        if self.profile is not None:
            session.add(
                ConversationOwner(
                    conversation_id=conversation_id,
                    membership_id=self.profile.membership_id,
                    session_id=self.profile.session_id,
                )
            )

    @asynccontextmanager
    async def session(self, operation: Operation = Operation.READ) -> AsyncGenerator[AsyncSession]:
        async with self.database.session() as session, session.begin():
            if operation != Operation.READ:
                await session.execute(text("BEGIN IMMEDIATE"))
            if self.profile is not None:
                await self.profile.require(session, operation)
            yield session
            if self.profile is not None:
                await self.profile.require(session, operation)
