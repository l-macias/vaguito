from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, String, Uuid, delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from vaguito.infrastructure.database.base import Base
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.memory.domain.entry import Entry, MemoryConflict


class MemoryRecord(Base):
    __tablename__ = "memory_entries"
    __table_args__ = (
        CheckConstraint("length(key) BETWEEN 1 AND 48", name="key_length"),
        CheckConstraint("length(CAST(value AS BLOB)) BETWEEN 1 AND 512", name="value_length"),
    )
    key: Mapped[str] = mapped_column(String(48), primary_key=True)
    version: Mapped[UUID] = mapped_column(Uuid, nullable=False, unique=True)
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


class SQLAlchemyMemoryRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def save(self, entry: Entry, *, expected: UUID | None) -> None:
        try:
            async with self._database.session() as session, session.begin():
                if expected is None:
                    session.add(
                        MemoryRecord(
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
        async with self._database.session() as session, session.begin():
            stmt = (
                delete(MemoryRecord)
                .where(MemoryRecord.version == version)
                .returning(MemoryRecord.key)
            )
            if await session.scalar(stmt) is None:
                raise MemoryConflict("El recuerdo cambió o ya fue eliminado.")

    async def page(self, after: str | None, limit: int) -> tuple[Entry, ...]:
        stmt = select(MemoryRecord).order_by(MemoryRecord.key).limit(limit)
        if after is not None:
            stmt = stmt.where(MemoryRecord.key > after)
        async with self._database.session() as session:
            return tuple(_entry(r) for r in await session.scalars(stmt))

    async def find_keys(self, keys: tuple[str, ...]) -> tuple[Entry, ...]:
        stmt = select(MemoryRecord).where(MemoryRecord.key.in_(keys))
        async with self._database.session() as session:
            return tuple(_entry(r) for r in await session.scalars(stmt))

    async def read(self, versions: tuple[UUID, ...]) -> tuple[Entry, ...]:
        stmt = select(MemoryRecord).where(MemoryRecord.version.in_(versions))
        async with self._database.session() as session:
            return tuple(_entry(r) for r in await session.scalars(stmt))
