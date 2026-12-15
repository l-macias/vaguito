from collections.abc import AsyncGenerator
from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.infrastructure.database.engine import Database


def get_database(request: Request) -> Database:
    return cast(Database, request.app.state.database)


async def get_session(
    database: Annotated[Database, Depends(get_database)],
) -> AsyncGenerator[AsyncSession, None]:
    async with database.session() as session:
        yield session


DatabaseDependency = Annotated[
    Database,
    Depends(get_database),
]

SessionDependency = Annotated[
    AsyncSession,
    Depends(get_session),
]
