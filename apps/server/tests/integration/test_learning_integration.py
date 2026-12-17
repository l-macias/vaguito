from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from test_conversation_turns_integration import local_service
from vaguito.cli.learning import build_learning
from vaguito.cli.natural import console
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.conversation.domain.turns import TurnCommand
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MemoryConflict, MemoryProblem
from vaguito.modules.memory.domain.learning import INSTRUCTION
from vaguito.modules.memory.infrastructure.learning import MemoryOrigin
from vaguito.modules.memory.infrastructure.repository import SQLAlchemyMemoryRepository


@pytest.fixture
async def learning_db(migrated_database: None) -> AsyncIterator[Database]:
    db = Database(get_settings().database_url)
    try:
        yield db
    finally:
        await db.close()


async def test_learn_then_reopen(learning_db: Database) -> None:
    db = learning_db
    service, adapter = await local_service(db, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(db))
    await memory.remember("privado", "solo perfil")
    adapter.answer = "texto del asistente"
    original = "Soy hincha de Rosario Central y me gusta la cerámica"
    inputs = iter(
        ["CHARLAR", original, "Hoy quiero pizza", "/revisar", "ANALIZAR", "GUARDAR", "", "/salir"]
    )

    def ask(_: str) -> str:
        answer = next(inputs)
        if answer == "ANALIZAR":
            adapter.answer = "1|club_futbol|Rosario Central\n1|pasatiempo|cerámica"
        return answer

    log: list[str] = []
    await console(
        service,
        memory,
        keys=("privado",),
        max_bytes=4096,
        ask=ask,
        write=log.append,
        learning=build_learning(db, service),
    )
    assert len(adapter.requests) == 3
    extraction = adapter.requests[-1]
    assert extraction.system_instruction == INSTRUCTION
    (message,) = extraction.messages
    assert original in message.content
    assert all(s not in message.content for s in ["solo perfil", "texto del asistente", "pizza"])
    reopened = MemoryService(SQLAlchemyMemoryRepository(db))
    (entry,) = await reopened.find_keys(("club_futbol", "pasatiempo"))
    assert entry.key == "club_futbol" and entry.value == "Rosario Central"
    ids = [UUID(s.split()[-1]) for s in log if s.startswith("Turno ")]
    async with db.session() as session:
        row = await session.get(MemoryOrigin, entry.version)
        assert row and row.source_turn == ids[0] and row.review_turn == ids[-1]
    replies = iter(["CHARLAR", "¿Qué club me gusta?", "/salir"])
    adapter.answer = "respuesta"
    await console(
        service,
        reopened,
        keys=("club_futbol",),
        max_bytes=4096,
        ask=lambda _: next(replies),
        write=log.append,
    )
    (fresh,) = adapter.requests[-1].messages
    assert "Rosario Central" in fresh.content and "solo perfil" not in fresh.content
    await reopened.forget(entry.version)
    assert not await reopened.find_keys(("club_futbol",))


async def test_no_send_on_cancel_reset_or_discard(learning_db: Database) -> None:
    db = learning_db
    service, adapter = await local_service(db, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(db))
    inputs = iter(
        [
            "CHARLAR",
            "Me encanta nadar",
            "/revisar",
            "",
            "/descartar",
            "/revisar",
            "Yo colecciono sellos",
            "/nuevo",
            "/revisar",
            "Me gusta el cine",
            "/sinmemoria",
            "/revisar",
            "/salir",
        ]
    )
    log: list[str] = []
    await console(
        service,
        memory,
        keys=(),
        max_bytes=4096,
        ask=lambda _: next(inputs),
        write=log.append,
        learning=build_learning(db, service),
    )
    assert len(adapter.requests) == 3 and not await memory.page()


async def test_approval_race_and_no_replay(learning_db: Database) -> None:
    db = learning_db
    service, adapter = await local_service(db, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(db))
    learning = build_learning(db, service)
    text = "Me gusta nadar"
    command = TurnCommand(
        conversation_id=(await service.create()).id, request_id=uuid4(), content=text
    )
    result = await service.submit(command)
    learning.observe(result, text)
    assert not await learning.extract(uuid4(), approved=False)
    adapter.answer = "1|deporte|nadar"
    (proposal,) = await learning.extract(uuid4(), approved=True)
    previous = await memory.remember("deporte", "correr")
    with pytest.raises(MemoryConflict):
        await learning.decide(proposal, confirmed=True)
    assert await memory.show(previous.version) == previous
    with pytest.raises(MemoryProblem):
        await learning.decide(proposal, confirmed=True)
    assert not await learning.extract(uuid4(), approved=True)
    assert len(adapter.requests) == 2
    async with db.session() as session:
        assert await session.scalar(select(MemoryOrigin)) is None


async def test_retraction_discards_previous_unreviewed_claim(learning_db: Database) -> None:
    db = learning_db
    service, adapter = await local_service(db, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(db))
    inputs = iter(["CHARLAR", "Soy hincha de Racing", "Era una broma", "/revisar", "/salir"])
    log: list[str] = []
    await console(
        service,
        memory,
        keys=(),
        max_bytes=4096,
        ask=lambda _: next(inputs),
        write=log.append,
        learning=build_learning(db, service),
    )
    assert len(adapter.requests) == 2
    assert any("Posible corrección" in line for line in log)
    assert not await memory.page()
