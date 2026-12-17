import asyncio
import json
import sys
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from vaguito.cli.chat import Chat
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.memory.application.adaptive import AdaptiveMemory, Proposal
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


async def test_adaptive_consent_and_stale_proposals(memory: MemoryService) -> None:
    adaptive = AdaptiveMemory(memory)

    async def propose(message: str) -> Proposal:
        (p,) = (await adaptive.plan(message, max_content_bytes=1000)).changes
        return p

    add = await propose("Mi color favorito es verde")
    assert not await adaptive.apply(add, confirmed=False)
    assert not await memory.page()
    assert await adaptive.apply(add, confirmed=True)
    with pytest.raises(MemoryConflict):
        await adaptive.apply(add, confirmed=True)
    same = await propose("Mi color favorito es verde")
    assert same.unchanged and not await adaptive.apply(same, confirmed=True)
    stale = await propose("Olvidá mi color favorito")
    change = await propose("Ahora mi color favorito es azul")
    assert change.previous and change.previous.value == "verde"
    assert not await adaptive.apply(change, confirmed=False)
    assert await adaptive.apply(change, confirmed=True)
    with pytest.raises(MemoryConflict):
        await adaptive.apply(stale, confirmed=True)
    with pytest.raises(MemoryConflict):
        await adaptive.apply(change, confirmed=True)
    current = await propose("Olvidá mi color favorito")
    assert current.previous and current.previous.value == "azul"
    assert not await adaptive.apply(current, confirmed=False)
    assert await adaptive.apply(current, confirmed=True)
    assert not await memory.page()
    assert (await propose("Olvidá mi color favorito")).unchanged


async def test_adaptive_budget_and_exact_lookup(memory: MemoryService) -> None:
    adaptive = AdaptiveMemory(memory)
    for index in range(101):
        await memory.remember(f"aux_{index}", "dato ajeno")
    city = await memory.remember("ciudad", "Córdoba")
    food = await memory.remember("comida_favorita", "Sopa")
    await memory.remember("otra_ciudad", "privado")
    question = "¿Qué cocino en mi ciudad?"
    maximum = len((await memory.prefix((city.version,)) + question).encode())
    limited = await adaptive.plan(question, max_content_bytes=maximum)
    assert limited.versions == (city.version,)
    assert [t.key for t in limited.omitted] == ["comida_favorita"]
    full = await adaptive.plan(question, max_content_bytes=8192)
    assert full.versions == (city.version, food.version)
    assert "Córdoba" not in repr(full)
    assert not (await adaptive.plan("Contame un cuento", max_content_bytes=8192)).versions
    with pytest.raises(MemoryProblem):
        await adaptive.plan(question, max_content_bytes=2)
    with pytest.raises(MemoryProblem):
        await memory.find_keys(("ciudad", "ciudad"))
    with pytest.raises(MemoryProblem):
        await memory.find_keys(("invalida!",))


async def test_local_chat_rejects_unconfirmed_and_separates_prompts(memory: MemoryService) -> None:
    output: list[str] = []
    answers = iter(["", "sí", "no", "sí"])
    chat = Chat(
        memory=AdaptiveMemory(memory),
        service=None,
        max_content_bytes=8192,
        ask=lambda _: next(answers),
        write=output.append,
    )
    await chat.process("Me llamo José y mi color favorito es verde")
    assert [e.key for e in await memory.page()] == ["color_favorito"]
    await chat.process("¿Cómo me llamo y cuál es mi color favorito?")
    assert any("no tengo registrado" in line for line in output)
    assert any('"verde"' in line for line in output)
    await chat.process("Olvidá mi color favorito")
    assert len(await memory.page()) == 1
    await chat.process("Olvidá mi color favorito")
    assert not await memory.page()
    assert chat.conversation_id is None


async def test_conditional_forget_checks_value_and_version(memory: MemoryService) -> None:
    adaptive = AdaptiveMemory(memory)
    entry = await memory.remember("color_favorito", "Verde")
    with pytest.raises(MemoryConflict):
        await adaptive.plan("Olvidá que mi color favorito es azul", max_content_bytes=8192)
    plan = await adaptive.plan("Olvidá que mi color favorito es el verde", max_content_bytes=8192)
    (change,) = plan.changes
    assert change.candidate.value is None
    await memory.change(entry.version, "azul")
    with pytest.raises(MemoryConflict):
        await adaptive.apply(change, confirmed=True)
    assert (await memory.page())[0].value == "azul"


async def test_chat_preference_synonyms_and_short_confirmation(memory: MemoryService) -> None:
    output: list[str] = []
    answers = iter(["s", "no", " S ", "", "si"])
    chat = Chat(
        memory=AdaptiveMemory(memory),
        service=None,
        max_content_bytes=8192,
        ask=lambda _: next(answers),
        write=output.append,
    )
    await chat.process("Mi comida favorita es la pizza.")
    await chat.process("Mi comida preferida es la pizza")
    for question in (
        "cual es mi comida favorita?",
        "mi comida predilecta cual es?",
        "¿Qué cocino?",
    ):
        await chat.process(question)
        assert output[-1] == 'Tu comida favorita es "pizza".'
    await chat.process("Ahora mi comida predilecta es el asado")
    assert (await memory.page())[0].value == "pizza"
    await chat.process("Cambiá mi comida preferida a asado")
    assert (await memory.page())[0].value == "asado"
    await chat.process("Olvidá mi comida predilecta")
    assert len(await memory.page()) == 1
    await chat.process("Olvidá mi comida favorita")
    assert not await memory.page()


async def test_local_chat_multi_recall_and_reminder(memory: MemoryService) -> None:
    await memory.remember("comida_favorita", "ravioles")
    await memory.remember("color_favorito", "violeta")
    before = await memory.page()
    lines: list[str] = []
    chat = Chat(
        memory=AdaptiveMemory(memory),
        service=None,
        max_content_bytes=4096,
        ask=lambda _: pytest.fail("Unexpected confirmation"),
        write=lines.append,
    )
    await chat.process("Me olvidé mi comida predilecta y el color que más me gusta. ¿Me decís?")
    assert set(lines) == {'Tu color favorito es "violeta".', 'Tu comida favorita es "ravioles".'}
    lines.clear()
    await chat.process("pero no me dijiste mi color")
    assert lines == ['Tu color favorito es "violeta".']
    for token in ("INTERPRETAR", "ver", "ENVIAR"):
        await chat.process(token)
        assert "confirmación" in lines[-1]
    assert await memory.page() == before
