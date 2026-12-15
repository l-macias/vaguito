import pytest
from sqlalchemy import text
from vaguito.infrastructure.database.engine import Database


@pytest.mark.asyncio
async def test_database_connection() -> None:
    database = Database("sqlite+aiosqlite:///:memory:")

    try:
        await database.check_connection()
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_database_session() -> None:
    database = Database("sqlite+aiosqlite:///:memory:")

    try:
        async with database.session() as session:
            result = await session.execute(text("SELECT 1"))

            assert result.scalar_one() == 1

    finally:
        await database.close()
