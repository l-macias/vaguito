import asyncio
import json
import sys
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MemoryConflict, MemoryProblem
from vaguito.modules.memory.infrastructure.repository import SQLAlchemyMemoryRepository

NOW = datetime(2026, 12, 16, tzinfo=UTC)


@pytest.fixture
async def memory(migrated_database: None) -> AsyncIterator[MemoryService]:
    db = Database(get_settings().database_url)
    try:
        yield MemoryService(SQLAlchemyMemoryRepository(db), clock=lambda: NOW)
    finally:
        await db.close()


async def test_explicit_versions_and_pagination(memory: MemoryService) -> None:
    first = await memory.remember("nombre", 'José "Pepe"')
    other = await memory.remember("color", "verde")
    with pytest.raises(MemoryConflict):
        await memory.remember("nombre", "reemplazo")
    assert await memory.page(limit=1) == (other,)
    assert await memory.page(after="color") == (first,)
    for limit in (0, 101, True):
        with pytest.raises(MemoryProblem):
            await memory.page(limit=limit)
    text = await memory.prefix((first.version, other.version))
    assert json.loads(text.splitlines()[1]) == {"nombre": first.value, "color": "verde"}
    assert text.index("nombre") < text.index("color")
    with pytest.raises(MemoryConflict):
        await memory.prefix((first.version, uuid4()))
    new = await memory.change(first.version, "Lucas")
    assert new.version != first.version
    with pytest.raises(MemoryConflict):
        await memory.forget(first.version)
    assert (await memory.show(new.version)).value == "Lucas"
    await memory.forget(new.version)
    recreated = await memory.remember("nombre", "Nora")
    with pytest.raises(MemoryConflict):
        await memory.change(new.version, "valor viejo")
    assert await memory.show(recreated.version) == recreated


async def test_optimistic_race_and_clock(memory: MemoryService) -> None:
    initial = await memory.remember("nombre", "inicial")

    async def update(value: str) -> bool:
        try:
            await memory.change(initial.version, value)
        except MemoryConflict:
            return False
        return True

    assert sorted(await asyncio.gather(update("uno"), update("dos"))) == [False, True]
    (item,) = await memory.page()
    assert item.value in ("uno", "dos")
    db = Database(get_settings().database_url)
    try:
        old = MemoryService(SQLAlchemyMemoryRepository(db), clock=lambda: NOW - timedelta(days=1))
        with pytest.raises(MemoryProblem):
            await old.change(item.version, "obsoleto")
        assert await old.show(item.version) == item
    finally:
        await db.close()


async def test_cli_persists_across_processes(migrated_database: None) -> None:
    async def cli(*args: str, value: str = "", code: int = 0) -> str:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-X",
            "utf8",
            "-m",
            "vaguito.cli.memory",
            *args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, err = await asyncio.wait_for(process.communicate((value + "\n").encode()), timeout=30)
        assert process.returncode == code
        assert b"secret-example" not in err
        return out.decode()

    saved = await cli("add", "alias", value="secret-example")
    assert "secret-example" not in saved and "secret-example" not in await cli("list")
    version = str(json.loads(saved)["version"])
    assert "secret-example" in await cli("show", version)
    updated = await cli("update", version, value="José")
    current = str(json.loads(updated)["version"])
    assert "José" in await cli("preview", current)
    await cli("forget", version, code=1)
    await cli("forget", current)
    assert json.loads(await cli("list")) == []
