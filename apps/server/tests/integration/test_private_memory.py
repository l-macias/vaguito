from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from test_conversation_turns_integration import NOW as EXECUTION_TIME
from test_conversation_turns_integration import LocalAdapter, LocalEstimator, seed
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.execution_registry import ExecutionRegistry
from vaguito.modules.ai.infrastructure.fallback_composition import build_fallback_gateway
from vaguito.modules.ai.infrastructure.fallback_settings import FallbackSettings
from vaguito.modules.ai.infrastructure.models.economics import AIUsageReservation
from vaguito.modules.ai.infrastructure.routing_settings import RoutingSettings
from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.domain.entities import Conversation
from vaguito.modules.conversation.domain.turns import TurnCommand, TurnResult
from vaguito.modules.conversation.infrastructure.private_dialogue import (
    PrivateDialogue,
    build_private_dialogue,
)
from vaguito.modules.conversation.infrastructure.turn_settings import ConversationSettings
from vaguito.modules.household.application.authorization import AccessDenied, Binding
from vaguito.modules.household.domain.identity import (
    Channel,
    Household,
    Identity,
    Membership,
    Person,
    Session,
    Terminal,
)
from vaguito.modules.household.infrastructure.models import MembershipRecord
from vaguito.modules.household.infrastructure.profile import PrivateProfile
from vaguito.modules.household.infrastructure.repository import SQLAlchemyHouseholds
from vaguito.modules.memory.application.retrieval import SelectiveTurns, catalog
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MemoryConflict
from vaguito.modules.memory.infrastructure.repository import SQLAlchemyMemoryRepository

NOW = datetime(2026, 12, 17, 12, tzinfo=UTC)


@pytest.fixture
async def db(migrated_database: None) -> AsyncIterator[Database]:
    database = Database(get_settings().database_url)
    try:
        yield database
    finally:
        await database.close()


class Source:
    def __init__(self, home: Household) -> None:
        self.member = Membership(id=uuid4(), household_id=home.id, person_id=uuid4(), active=True)
        self.binding = Binding(terminal_id=uuid4(), session_id=uuid4())
        self.identity = Identity(
            home=home,
            membership=self.member,
            person=Person(id=self.member.person_id),
            terminal=Terminal(
                id=self.binding.terminal_id,
                household_id=home.id,
                current_session_id=self.binding.session_id,
                channel=Channel.PRIVATE,
                revoked=False,
            ),
            session=Session(
                id=self.binding.session_id,
                terminal_id=self.binding.terminal_id,
                household_id=home.id,
                membership_id=self.member.id,
                issued_at=NOW,
                expires_at=NOW + timedelta(minutes=5),
                revoked=False,
            ),
        )
        self.now = NOW
        self.calls = 0
        self.stop_at = -1
        self.revoked = False

    async def current(self, session: AsyncSession, binding: Binding) -> Identity | None:
        self.calls += 1
        if self.calls == self.stop_at:
            self.revoked = True
        return None if self.revoked else self.identity

    async def open(self, db: Database, member: UUID | None = None) -> PrivateProfile:
        return await PrivateProfile.open(
            db,
            source=self,
            binding=self.binding,
            membership_id=member or self.member.id,
            clock=lambda: self.now,
        )

    async def register(self, db: Database) -> MemoryService:
        await SQLAlchemyHouseholds(db).register(self.member)
        return MemoryService(SQLAlchemyMemoryRepository(db, profile=await self.open(db)))


async def dialogue(
    db: Database, source: Source, *, scenario: str = "success", initialize: bool = True
) -> tuple[PrivateDialogue, LocalAdapter]:
    if initialize:
        await seed(db, scenario)
    adapter = LocalAdapter(scenario)
    registry = ExecutionRegistry(require_preflight=True)
    registry.register_text(adapter, prepare=adapter.prepare)
    gateway = build_fallback_gateway(
        db,
        registry=registry,
        estimator=LocalEstimator(),
        settings=RoutingSettings(ai_routing_max_candidates=10),
        fallback_settings=FallbackSettings(ai_fallback_max_attempts=2),
        clock=lambda: EXECUTION_TIME,
        timeout_seconds=5,
    )
    return build_private_dialogue(
        await source.open(db),
        gateway=gateway,
        conversation_settings=ConversationSettings(
            conversation_max_messages=3, conversation_max_output_tokens=10
        ),
        token_settings=TokenEstimationSettings(),
        clock=lambda: EXECUTION_TIME,
    ), adapter


async def test_derived_profile_and_catalog(db: Database) -> None:
    home = Household(id=uuid4())
    first, second = Source(home), Source(home)
    a, b = await first.register(db), await second.register(db)
    await MemoryService(SQLAlchemyMemoryRepository(db)).remember("nombre", "Anterior")
    one = await a.remember("nombre", "Ana")
    two = await b.remember("nombre", "Luis")
    await b.remember("deporte", "remo")
    assert await catalog(a, ()) == (one,)
    with pytest.raises(AccessDenied):
        await first.open(db, second.member.id)
    with pytest.raises(MemoryConflict):
        await a.prefix((one.version, two.version))
    with pytest.raises(MemoryConflict):
        await a.forget(two.version)
    assert await b.show(two.version) == two
    new = await a.change(one.version, "Luz")
    assert await a.page() == (new,)
    await a.forget(new.version)
    assert await a.page() == ()
    raw = SQLAlchemyMemoryRepository(db, boundary=(await second.open(db)).boundary)
    with pytest.raises(AccessDenied):
        await catalog(MemoryService(raw), ())


async def test_live_membership_and_identity(db: Database) -> None:
    source = Source(Household(id=uuid4()))
    memory = await source.register(db)
    old = source.identity
    for variant in (
        replace(old, terminal=replace(old.terminal, channel=Channel.SHARED)),
        replace(old, terminal=replace(old.terminal, current_session_id=uuid4())),
        replace(old, session=replace(old.session, revoked=True)),
        replace(
            old, session=replace(old.session, membership_id=None), person=None, membership=None
        ),
        replace(
            old,
            session=replace(old.session, expires_at=old.session.expires_at + timedelta(minutes=1)),
        ),
    ):
        source.identity = variant
        with pytest.raises(AccessDenied):
            await memory.page()
    source.identity = old
    source.now = old.session.expires_at
    with pytest.raises(AccessDenied):
        await memory.remember("nombre", "Prueba")
    source.now = NOW
    async with db.session() as session, session.begin():
        await session.execute(update(MembershipRecord).values(active=False))
    with pytest.raises(AccessDenied):
        await memory.find_keys(("nombre",))
    with pytest.raises(AccessDenied):
        await memory.remember("nombre", "Prueba")


async def test_revocation_rolls_back_write(db: Database) -> None:
    source = Source(Household(id=uuid4()))
    memory = await source.register(db)
    source.stop_at = source.calls + 2
    with pytest.raises(AccessDenied):
        await memory.remember("nombre", "Prueba")
    source.revoked = False
    assert await memory.page() == ()


@pytest.mark.parametrize("empty", [True, False])
async def test_block_before_dispatch_and_reservation(db: Database, empty: bool) -> None:
    source = Source(Household(id=uuid4()))
    memory = await source.register(db)
    private, adapter = await dialogue(db, source)
    service = private.turns
    if not empty:
        await memory.remember("ciudad", "Lima")

    def revoke(_: str) -> None:
        source.revoked = True

    selected = SelectiveTurns(
        service,
        service,
        memory,
        await catalog(memory, ()),
        max_bytes=4096,
        query_bytes=4096,
        report=revoke,
    )
    chat = await selected.create()
    source.revoked = empty
    with pytest.raises(AccessDenied):
        await selected.submit(
            TurnCommand(request_id=uuid4(), conversation_id=chat.id, content="Hola")
        )
    assert source.revoked
    assert not adapter.requests and not adapter.preparations
    async with db.session() as session:
        assert await session.scalar(select(func.count()).select_from(AIUsageReservation)) == 0


async def test_revoke_after_selection_prevents_second_request(db: Database) -> None:
    source = Source(Household(id=uuid4()))
    memory = await source.register(db)
    private, adapter = await dialogue(db, source)
    service = private.turns
    await memory.remember("ciudad", "Lima")
    adapter.answer = "1"

    class Selector:
        async def submit_isolated(
            self, *, request_id: UUID, content: str, system_instruction: str
        ) -> TurnResult:
            result = await service.submit_isolated(
                request_id=request_id, content=content, system_instruction=system_instruction
            )
            source.revoked = True
            return result

    selected = SelectiveTurns(
        service,
        Selector(),
        memory,
        await catalog(memory, ()),
        max_bytes=4096,
        query_bytes=4096,
        report=lambda _: None,
    )
    chat = await selected.create()
    with pytest.raises(AccessDenied):
        await selected.submit(
            TurnCommand(request_id=uuid4(), conversation_id=chat.id, content="Hola")
        )
    (tech,) = adapter.requests
    assert "ciudad" in tech.messages[0].content and "Lima" not in tech.messages[0].content
    async with db.session() as session:
        assert await session.scalar(select(func.count()).select_from(AIUsageReservation)) == 1


@pytest.mark.parametrize("revoke", [False, True])
async def test_revalidate_output_after_completed_turn(db: Database, revoke: bool) -> None:
    source = Source(Household(id=uuid4()))
    memory = await source.register(db)
    private, adapter = await dialogue(db, source)
    service = private.turns

    class Replies:
        async def create(self, *, system_instruction: str | None = None) -> Conversation:
            return await service.create(system_instruction=system_instruction)

        async def submit(self, command: TurnCommand) -> TurnResult:
            result = await service.submit(command)
            source.revoked = revoke
            return result

    selected = SelectiveTurns(
        Replies(), service, memory, (), max_bytes=4096, query_bytes=4096, report=lambda _: None
    )
    chat = await selected.create()
    command = TurnCommand(request_id=uuid4(), conversation_id=chat.id, content="Hola")
    if revoke:
        with pytest.raises(AccessDenied):
            await selected.submit(command)
    else:
        assert (await selected.submit(command)).assistant.content == "respuesta"
    assert len(adapter.requests) == 1
    source.revoked = False
    assert (await service.get_turn(command.request_id)).status.value == "completed"
    async with db.session() as session:
        row = await session.get(AIUsageReservation, command.request_id)
        assert row is not None and row.status == "finalized"
