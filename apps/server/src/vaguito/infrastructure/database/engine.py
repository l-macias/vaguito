from contextlib import AbstractContextManager
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from vaguito.infrastructure.database.ownership import execution_guard
from vaguito.infrastructure.database.sqlite import configure_sqlite


class Database:
    def __init__(self, url: str) -> None:
        self._engine: AsyncEngine = create_async_engine(
            url,
            pool_pre_ping=True,
        )

        configure_sqlite(self._engine)

        self._session_factory = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

    def execution_guard(self, identity: UUID) -> AbstractContextManager[None]:
        return execution_guard(self._engine.url, identity)

    def session(self) -> AsyncSession:
        return self._session_factory()

    async def check_connection(self) -> None:
        async with self._engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def close(self) -> None:
        await self._engine.dispose()
