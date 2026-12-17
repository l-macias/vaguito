import json
from collections.abc import AsyncIterator
from uuid import UUID

import pytest
from test_conversation_turns_integration import local_service
from vaguito.cli.natural import console
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.fallback_execution import FallbackStoppedError
from vaguito.modules.conversation.infrastructure.recovery import SQLAlchemyTurnRecovery
from vaguito.modules.memory.application.retrieval import catalog
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MemoryProblem
from vaguito.modules.memory.domain.retrieval import INSTRUCTION
from vaguito.modules.memory.infrastructure.repository import SQLAlchemyMemoryRepository


@pytest.fixture
async def retrieval_db(migrated_database: None) -> AsyncIterator[Database]:
    db = Database(get_settings().database_url)
    try:
        yield db
    finally:
        await db.close()


async def test_retrieval_isolation_and_resets(retrieval_db: Database) -> None:
    db = retrieval_db
    service, adapter = await local_service(db, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(db))
    await memory.remember("club_futbol", "San Lorenzo")
    await memory.remember("comida_favorita", "risotto")
    inputs = iter(
        [
            "CHARLAR",
            "Me voy a la cancha",
            "¿Qué libro leo?",
            "/nuevo",
            "¿Qué ceno?",
            "/sinmemoria",
            "Hola",
            "/salir",
        ]
    )

    def ask(_: str) -> str:
        text = next(inputs)
        adapter.answer = {"Me voy a la cancha": "1", "¿Qué ceno?": "2"}.get(text, "0")
        return text

    out: list[str] = []
    await console(
        service, memory, keys=(), max_bytes=4096, ask=ask, write=out.append, selector=service
    )
    tech, football, other, book, dinner, meal, cleared = adapter.requests
    for request in [tech, other, dinner]:
        assert request.system_instruction == INSTRUCTION
        (single,) = request.messages
        assert "San Lorenzo" not in single.content and "risotto" not in single.content
        assert json.loads(single.content)["campos"] == {"1": "club_futbol", "2": "comida_favorita"}
    assert json.loads(other.messages[0].content)["mensaje"] == "¿Qué libro leo?"
    assert "San Lorenzo" in football.messages[0].content
    assert "risotto" not in football.messages[0].content
    assert len(book.messages) == 3 and book.messages[-1].content == "¿Qué libro leo?"
    assert book.messages[0].content == "Me voy a la cancha"
    assert len(meal.messages) == 1 and "risotto" in meal.messages[0].content
    assert "San Lorenzo" not in meal.messages[0].content
    assert len(cleared.messages) == 1 and cleared.messages[0].content == "Hola"
    assert "Memoria adjunta: club_futbol" in out
    assert "Memoria adjunta: ninguna" in out
    ids = [UUID(line.split()[-1]) for line in out if line.startswith(("Selección ", "Turno "))]
    assert len(set(ids)) == 7
    for identity in ids:
        assert (
            await SQLAlchemyTurnRecovery(db).inspect(identity)
        ).evidence.value == "finalized_known"


async def test_retrieval_invalid_selection_and_explicit_scope(retrieval_db: Database) -> None:
    db = retrieval_db
    service, adapter = await local_service(db, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(db))
    await memory.remember("club", "Talleres")
    await memory.remember("privado", "sin compartir")
    adapter.answer = "1,2"
    inputs = iter(["CHARLAR", "Consulta", "/salir"])
    await console(
        service,
        memory,
        keys=("club",),
        max_bytes=4096,
        ask=lambda _: next(inputs),
        write=lambda _: None,
        selector=service,
    )
    tech, normal = adapter.requests
    assert "privado" not in tech.messages[0].content
    assert normal.messages[0].content == "Consulta"


async def test_retrieval_privacy_and_cancellation(retrieval_db: Database) -> None:
    service, adapter = await local_service(retrieval_db, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(retrieval_db))
    await memory.remember("hobby", "natación")
    for answers in [[""], ["CHARLAR", "Mi contraseña es privada", "/salir"]]:
        inputs = iter(answers)
        await console(
            service,
            memory,
            keys=(),
            max_bytes=4096,
            ask=lambda _, it=inputs: next(it),
            write=lambda _: None,
            selector=service,
        )
    assert not adapter.requests
    for i in range(32):
        await memory.remember(f"dato_{i}", "texto")
    with pytest.raises(MemoryProblem):
        await catalog(memory, ())


async def test_retrieval_timeout_does_not_dispatch_chat(retrieval_db: Database) -> None:
    service, adapter = await local_service(retrieval_db, "timeout")
    memory = MemoryService(SQLAlchemyMemoryRepository(retrieval_db))
    await memory.remember("hobby", "correr")
    inputs = iter(["CHARLAR", "Hola"])
    with pytest.raises(FallbackStoppedError):
        await console(
            service,
            memory,
            keys=(),
            max_bytes=4096,
            ask=lambda _: next(inputs),
            write=lambda _: None,
            selector=service,
        )
    assert len(adapter.requests) == 1 and adapter.requests[0].system_instruction == INSTRUCTION
    assert len(await SQLAlchemyTurnRecovery(retrieval_db).pending(10)) == 1


async def test_retrieval_stale_profile_and_multiple_topics(retrieval_db: Database) -> None:
    from uuid import uuid4

    from vaguito.modules.conversation.domain.turns import TurnCommand
    from vaguito.modules.memory.application.retrieval import SelectiveTurns
    from vaguito.modules.memory.domain.entry import MemoryConflict

    service, adapter = await local_service(retrieval_db, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(retrieval_db))
    first = await memory.remember("deporte", "remo")
    await memory.remember("museo", "Castagnino")
    await memory.remember("pais", "Argentina")
    log: list[str] = []
    selected = SelectiveTurns(
        service,
        service,
        memory,
        await catalog(memory, ()),
        max_bytes=4096,
        query_bytes=4096,
        report=log.append,
    )
    chat = await selected.create()
    adapter.answer = "2,1"
    await selected.submit(
        TurnCommand(request_id=uuid4(), conversation_id=chat.id, content="Dos temas")
    )
    actual = adapter.requests[-1].messages[-1].content
    assert "remo" in actual and "Castagnino" in actual and "Argentina" not in actual
    await memory.change(first.version, "fútbol")
    with pytest.raises(MemoryConflict):
        await selected.submit(
            TurnCommand(request_id=uuid4(), conversation_id=chat.id, content="¿Y ahora?")
        )
    assert len(adapter.requests) == 2
