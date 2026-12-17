from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from test_conversation_turns_integration import NOW
from test_private_memory import Source, dialogue
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.fallback_execution import FallbackStoppedError
from vaguito.modules.ai.infrastructure.models.economics import AIUsageReservation
from vaguito.modules.conversation.domain.exceptions import ConversationNotFoundError
from vaguito.modules.conversation.domain.recovery import Evidence, ResolveTurn
from vaguito.modules.conversation.domain.turns import TurnCommand, TurnNotFoundError
from vaguito.modules.conversation.infrastructure.recovery import SQLAlchemyTurnRecovery
from vaguito.modules.conversation.infrastructure.repository import SQLAlchemyConversationRepository
from vaguito.modules.household.application.authorization import AccessDenied, Binding
from vaguito.modules.household.domain.identity import Household
from vaguito.modules.memory.domain.entry import MemoryProblem
from vaguito.modules.memory.infrastructure.learning import MemoryOrigin

CONFIG = Path(__file__).resolve().parents[4] / "alembic.ini"


@pytest.fixture
async def db(migrated_database: None) -> AsyncIterator[Database]:
    database = Database(get_settings().database_url)
    try:
        yield database
    finally:
        await database.close()


async def test_foreign_target_denied_before_selector_or_claim(db: Database) -> None:
    home = Household(id=uuid4())
    a, b = Source(home), Source(home)
    await a.register(db)
    await b.register(db)
    first, _ = await dialogue(db, a)
    second, adapter = await dialogue(db, b, initialize=False)
    chat = await first.turns.create(system_instruction="privado")
    await second.memory.remember("club", "Racing")
    selector = await second.selective((), report=lambda _: None)
    command = TurnCommand(request_id=uuid4(), conversation_id=chat.id, content="Hola")
    with pytest.raises(AccessDenied):
        await selector.submit(command)
    with pytest.raises(ConversationNotFoundError):
        await second.turns.submit(command)
    for profile in (None, await b.open(db)):
        repo = SQLAlchemyConversationRepository(db, max_page_size=5, profile=profile)
        with pytest.raises(ConversationNotFoundError):
            await repo.get(chat.id)
        with pytest.raises(ConversationNotFoundError):
            await repo.read_messages(
                conversation_id=chat.id, before_sequence=None, limit=1, expected_revision=0
            )
        with pytest.raises(ConversationNotFoundError):
            await repo.archive(previous=chat, updated=chat.archive(now=NOW))
    assert not adapter.requests and not adapter.preparations
    async with db.session() as session:
        assert await session.scalar(select(func.count()).select_from(AIUsageReservation)) == 0


async def test_private_selection_and_review(db: Database) -> None:
    home = Household(id=uuid4())
    a, b = Source(home), Source(home)
    await a.register(db)
    await b.register(db)
    first, adapter = await dialogue(db, a)
    second, other = await dialogue(db, b, initialize=False)
    await first.memory.remember("ciudad", "Lima")
    await second.memory.remember("ciudad", "Quito")
    await second.memory.remember("mascota", "Bruma")
    selected = await first.selective((), report=lambda _: None)
    chat = await selected.create()
    adapter.answer = "1"
    text = "Me gusta nadar"
    result = await selected.submit(
        TurnCommand(request_id=uuid4(), conversation_id=chat.id, content=text)
    )
    tech, answer = adapter.requests
    assert "mascota" not in tech.messages[0].content
    assert "Lima" in answer.messages[0].content and "Quito" not in answer.messages[0].content
    second.learning.observe(result, text)
    with pytest.raises(MemoryProblem):
        await second.learning.extract(uuid4(), approved=True)
    assert not other.requests and not second.learning.sources
    first.learning.observe(result, text)
    adapter.answer = "1|deporte|nadar"
    review = uuid4()
    (proposal,) = await first.learning.extract(review, approved=True)
    entry = await first.learning.decide(proposal, confirmed=True)
    assert entry and await first.memory.show(entry.version) == entry
    assert not await second.memory.find_keys(("deporte",))
    for turn_id in (result.turn.id, review):
        with pytest.raises(TurnNotFoundError):
            await second.turns.get_turn(turn_id)
        with pytest.raises(TurnNotFoundError):
            await SQLAlchemyTurnRecovery(db).inspect(turn_id)
    async with db.session() as session:
        origin = await session.get(MemoryOrigin, entry.version)
        assert origin and origin.review_turn == review and origin.source_turn == result.turn.id


async def test_interrupted_approval_clears_batch(db: Database) -> None:
    source = Source(Household(id=uuid4()))
    await source.register(db)
    private, adapter = await dialogue(db, source)
    chat = await private.turns.create()
    text = "Me gusta nadar y pintar"
    result = await private.turns.submit(
        TurnCommand(request_id=uuid4(), conversation_id=chat.id, content=text)
    )
    private.learning.observe(result, text)
    adapter.answer = "1|deporte|nadar\n1|pasatiempo|pintar"
    one, two = await private.learning.extract(uuid4(), approved=True)
    source.revoked = True
    with pytest.raises(AccessDenied):
        await private.learning.decide(one, confirmed=True)
    source.revoked = False
    with pytest.raises(MemoryProblem):
        await private.learning.decide(two, confirmed=True)
    assert not await private.memory.page()
    async with db.session() as session:
        assert await session.scalar(select(MemoryOrigin)) is None


async def test_private_pending_rotation_and_resolution(db: Database) -> None:
    home = Household(id=uuid4())
    a, b = Source(home), Source(home)
    await a.register(db)
    await b.register(db)
    first, adapter = await dialogue(db, a, scenario="timeout")
    second, _ = await dialogue(db, b, initialize=False)
    chat = await first.turns.create()
    command = TurnCommand(request_id=uuid4(), conversation_id=chat.id, content="Hola")
    with pytest.raises(FallbackStoppedError):
        await first.turns.submit(command)
    decision = ResolveTurn(
        turn_id=command.request_id, expected=Evidence.UNKNOWN, confirm_offline=True
    )
    for recovery in (second.recovery, SQLAlchemyTurnRecovery(db)):
        assert not await recovery.pending(1)
        with pytest.raises(TurnNotFoundError):
            await recovery.inspect(command.request_id)
        with pytest.raises(TurnNotFoundError):
            await recovery.resolve(decision)
    new = uuid4()
    a.binding = Binding(terminal_id=a.binding.terminal_id, session_id=new)
    a.identity = replace(
        a.identity,
        terminal=replace(a.identity.terminal, current_session_id=new),
        session=replace(a.identity.session, id=new),
    )
    with pytest.raises(AccessDenied):
        await first.recovery.pending(1)
    fresh = await a.open(db)
    repo = SQLAlchemyConversationRepository(db, max_page_size=3, profile=fresh)
    with pytest.raises(ConversationNotFoundError):
        await repo.get(chat.id)
    recovery = SQLAlchemyTurnRecovery(db, profile=fresh, clock=lambda: NOW + timedelta(minutes=10))
    (pending,) = await recovery.pending(1)
    assert pending.turn.id == command.request_id
    resolved, changed = await recovery.resolve(decision)
    assert changed and resolved.turn.status.value == "failed"
    assert not await recovery.pending(1) and len(adapter.requests) == 1


async def test_block_downgrade_with_private_chat(db: Database, tmp_path: Path) -> None:
    import asyncio
    import sys

    from vaguito.modules.conversation.infrastructure.history import ConversationOwner

    source = Source(Household(id=uuid4()))
    await source.register(db)
    private, _ = await dialogue(db, source)
    chat = await private.turns.create()
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "alembic",
        "-c",
        str(CONFIG),
        "downgrade",
        "b649e1af308d",
        cwd=tmp_path,
        stderr=asyncio.subprocess.PIPE,
    )
    _, err = await asyncio.wait_for(process.communicate(), timeout=60)
    assert process.returncode and b"Downgrade blocked" in err
    async with db.session() as session:
        assert await session.get(ConversationOwner, chat.id) is not None


@pytest.mark.parametrize("during_generation", [False, True])
async def test_engine_rechecks_without_selector(
    db: Database, monkeypatch: pytest.MonkeyPatch, during_generation: bool
) -> None:
    from uuid import UUID

    from vaguito.modules.conversation.application.context_builder import ContextBuilder
    from vaguito.modules.conversation.domain.context_window import ContextWindow
    from vaguito.modules.conversation.domain.entities import Conversation
    from vaguito.modules.conversation.domain.turns import GeneratedReply
    from vaguito.modules.conversation.infrastructure.ai_generator import AIConversationGenerator

    source = Source(Household(id=uuid4()))
    await source.register(db)
    private, adapter = await dialogue(db, source)
    chat = await private.turns.create()
    command = TurnCommand(request_id=uuid4(), conversation_id=chat.id, content="Consulta")
    original_build = ContextBuilder.build
    original_generate = AIConversationGenerator.generate

    async def build(
        self: ContextBuilder, conversation: Conversation, *, user_prefix: str = ""
    ) -> ContextWindow:
        context = await original_build(self, conversation, user_prefix=user_prefix)
        if not during_generation:
            source.revoked = True
        return context

    async def generate(
        self: AIConversationGenerator, *, turn_id: UUID, context: ContextWindow
    ) -> GeneratedReply:
        reply = await original_generate(self, turn_id=turn_id, context=context)
        source.revoked = True
        return reply

    monkeypatch.setattr(ContextBuilder, "build", build)
    monkeypatch.setattr(AIConversationGenerator, "generate", generate)
    with pytest.raises(AccessDenied):
        await private.turns.submit(command)
    assert len(adapter.requests) == int(during_generation)
    source.revoked = False
    inspection = await private.recovery.inspect(command.request_id)
    assert inspection.turn.status.value == ("completed" if during_generation else "failed")
    assert inspection.evidence == (Evidence.KNOWN if during_generation else Evidence.ABSENT)
