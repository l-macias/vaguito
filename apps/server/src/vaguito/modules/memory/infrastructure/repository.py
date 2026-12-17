from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ColumnElement,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Uuid,
    and_,
    delete,
    select,
    text,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from vaguito.infrastructure.database.base import Base
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.conversation.infrastructure.history import History
from vaguito.modules.conversation.infrastructure.models import ConversationRecord
from vaguito.modules.household.application.authorization import AccessDenied
from vaguito.modules.household.domain.access import Boundary, Operation, Scope
from vaguito.modules.household.infrastructure.models import HouseholdRecord, MembershipRecord
from vaguito.modules.household.infrastructure.profile import PrivateProfile
from vaguito.modules.memory.domain.entry import Entry, MemoryConflict


class MemoryRecord(Base):
    __tablename__ = "memory_entries"
    __table_args__ = (
        CheckConstraint("owner_id IS NULL OR household_id IS NOT NULL", name="owner_home"),
        ForeignKeyConstraint(
            ["household_id", "owner_id"],
            [MembershipRecord.household_id, MembershipRecord.person_id],
        ),
        Index("uq_memory_legacy", "key", unique=True, sqlite_where=text("household_id IS NULL")),
        Index(
            "uq_memory_shared",
            "household_id",
            "key",
            unique=True,
            sqlite_where=text("household_id IS NOT NULL AND owner_id IS NULL"),
        ),
        Index(
            "uq_memory_personal",
            "household_id",
            "owner_id",
            "key",
            unique=True,
            sqlite_where=text("owner_id IS NOT NULL"),
        ),
        CheckConstraint("length(key) BETWEEN 1 AND 48", name="key_length"),
        CheckConstraint("length(CAST(value AS BLOB)) BETWEEN 1 AND 512", name="value_length"),
    )
    key: Mapped[str] = mapped_column(String(48), nullable=False)
    version: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    household_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey(HouseholdRecord.id))
    owner_id: Mapped[UUID | None] = mapped_column(Uuid)
    value: Mapped[str] = mapped_column(String(512), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def _entry(record: MemoryRecord) -> Entry:
    at = record.updated_at
    return Entry(
        key=record.key,
        version=record.version,
        value=record.value,
        updated_at=at if at.tzinfo else at.replace(tzinfo=UTC),
    )


_LEGACY = Boundary(scope=Scope.LEGACY, household_id=None, owner_id=None)


class SQLAlchemyMemoryRepository:
    """One SQL namespace. Only trusted server code may choose it."""

    def __init__(
        self,
        database: Database,
        *,
        boundary: Boundary = _LEGACY,
        profile: PrivateProfile | None = None,
    ) -> None:
        if type(boundary) is not Boundary:
            raise ValueError("Invalid boundary.")
        if profile is not None:
            if profile.database is not database or boundary != _LEGACY:
                raise ValueError("A private profile determines its own database and scope.")
            boundary = profile.boundary
        self._profile = profile
        self._database = database
        self._boundary = boundary

    async def check_access(self, operation: Operation) -> None:
        if self._profile is not None:
            await self._profile.check(operation)
        elif self._boundary != _LEGACY:
            # Raw storage scopes alone cannot authorize a dialogue.
            raise AccessDenied()

    async def check_target(self, conversation_id: UUID) -> None:
        history = History(self._database, self._profile)
        async with history.session() as session:
            found = await session.scalar(
                select(ConversationRecord.id).where(
                    ConversationRecord.id == conversation_id,
                    history.includes(ConversationRecord.id),
                )
            )
            if found is None:
                raise AccessDenied()

    @asynccontextmanager
    async def _session(self, operation: Operation) -> AsyncGenerator[AsyncSession]:
        async with self._database.session() as session, session.begin():
            if self._profile is not None:
                if operation is not Operation.READ:
                    # Acquire the SQLite writer lock before validating membership.
                    await session.execute(text("BEGIN IMMEDIATE"))
                await self._profile.require(session, operation)
            yield session
            if self._profile is not None:
                await self._profile.require(session, operation)

    def _within(self) -> ColumnElement[bool]:
        return and_(
            MemoryRecord.household_id == self._boundary.household_id,
            MemoryRecord.owner_id == self._boundary.owner_id,
        )

    async def save(self, entry: Entry, *, expected: UUID | None) -> None:
        try:
            async with self._session(Operation.CHANGE) as session:
                if expected is None:
                    session.add(
                        MemoryRecord(
                            household_id=self._boundary.household_id,
                            owner_id=self._boundary.owner_id,
                            key=entry.key,
                            version=entry.version,
                            value=entry.value,
                            updated_at=entry.updated_at,
                        )
                    )
                    await session.flush()
                    return
                stmt = (
                    update(MemoryRecord)
                    .where(
                        self._within(),
                        MemoryRecord.key == entry.key,
                        MemoryRecord.version == expected,
                        MemoryRecord.updated_at <= entry.updated_at,
                    )
                    .values(version=entry.version, value=entry.value, updated_at=entry.updated_at)
                    .returning(MemoryRecord.version)
                )
                if await session.scalar(stmt) is None:
                    raise MemoryConflict("El recuerdo cambió o ya fue eliminado.")
        except IntegrityError:
            raise MemoryConflict("Clave ocupada o conflicto de integridad.") from None

    async def delete(self, version: UUID) -> None:
        async with self._session(Operation.DELETE) as session:
            stmt = (
                delete(MemoryRecord)
                .where(self._within(), MemoryRecord.version == version)
                .returning(MemoryRecord.key)
            )
            if await session.scalar(stmt) is None:
                raise MemoryConflict("El recuerdo cambió o ya fue eliminado.")

    async def page(self, after: str | None, limit: int) -> tuple[Entry, ...]:
        stmt = select(MemoryRecord).where(self._within()).order_by(MemoryRecord.key).limit(limit)
        if after is not None:
            stmt = stmt.where(MemoryRecord.key > after)
        async with self._session(Operation.READ) as session:
            return tuple(_entry(r) for r in await session.scalars(stmt))

    async def find_keys(self, keys: tuple[str, ...]) -> tuple[Entry, ...]:
        stmt = select(MemoryRecord).where(self._within()).where(MemoryRecord.key.in_(keys))
        async with self._session(Operation.READ) as session:
            return tuple(_entry(r) for r in await session.scalars(stmt))

    async def read(self, versions: tuple[UUID, ...]) -> tuple[Entry, ...]:
        stmt = select(MemoryRecord).where(self._within()).where(MemoryRecord.version.in_(versions))
        async with self._session(Operation.READ) as session:
            return tuple(_entry(r) for r in await session.scalars(stmt))
