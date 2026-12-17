"""Offline acceptance of stage 05 through the real local authentication boundary."""

import json
from collections.abc import AsyncIterator
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from test_conversation_turns_integration import NOW, LocalAdapter, LocalEstimator, seed
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.execution_registry import ExecutionRegistry
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    TextGenerationRequest,
    TextGenerationResponse,
)
from vaguito.modules.ai.infrastructure.fallback_composition import build_fallback_gateway
from vaguito.modules.ai.infrastructure.fallback_settings import FallbackSettings
from vaguito.modules.ai.infrastructure.models.economics import AIUsageReservation
from vaguito.modules.ai.infrastructure.routing_settings import RoutingSettings
from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.domain.turns import TurnCommand, TurnNotFoundError
from vaguito.modules.conversation.infrastructure.ai_generator import RoutedGenerator
from vaguito.modules.conversation.infrastructure.local_chat import LocalChat
from vaguito.modules.conversation.infrastructure.private_dialogue import build_private_dialogue
from vaguito.modules.conversation.infrastructure.turn_settings import ConversationSettings
from vaguito.modules.household.application.authorization import AccessDenied
from vaguito.modules.household.application.credentials import Credential, LocalRequest
from vaguito.modules.household.domain.identity import Channel, Membership
from vaguito.modules.household.infrastructure.repository import SQLAlchemyHouseholds
from vaguito.modules.household.infrastructure.session_models import DenialRecord
from vaguito.modules.household.infrastructure.sessions import LocalSessions
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MemoryConflict
from vaguito.modules.memory.infrastructure.learning import MemoryOrigin
from vaguito.modules.memory.infrastructure.repository import (
    MemoryRecord,
    SQLAlchemyMemoryRepository,
)


@pytest.fixture
async def db(migrated_database: None) -> AsyncIterator[Database]:
    database = Database(get_settings().database_url)
    try:
        await seed(database, "success")
        yield database
    finally:
        await database.close()


async def reservations(db: Database) -> set[UUID]:
    async with db.session() as session:
        rows = (await session.scalars(select(AIUsageReservation))).all()
        assert all(row.status == "finalized" and row.actual_tokens == 5 for row in rows)
        return {row.id for row in rows}


def local_gateway(db: Database, adapter: LocalAdapter) -> RoutedGenerator:
    registry = ExecutionRegistry(require_preflight=True)
    registry.register_text(adapter, prepare=adapter.prepare)
    return build_fallback_gateway(
        db,
        registry=registry,
        estimator=LocalEstimator(),
        settings=RoutingSettings(ai_routing_max_candidates=10),
        fallback_settings=FallbackSettings(ai_fallback_max_attempts=2),
        clock=lambda: NOW,
        timeout_seconds=5,
    )


async def test_one_terminal_two_people_guest_and_revocation(db: Database) -> None:
    home = uuid4()
    first = Membership(id=uuid4(), household_id=home, person_id=uuid4(), active=True)
    second = replace(first, id=uuid4(), person_id=uuid4())
    households = SQLAlchemyHouseholds(db)
    for member in (first, second):
        await households.register(member)
    legacy = MemoryService(SQLAlchemyMemoryRepository(db))
    old = await legacy.remember("nombre", "Anterior")
    await legacy.remember("clave_antigua", "histórico")
    sessions = LocalSessions(db, clock=lambda: NOW)
    terminal = await sessions.enroll(home, channel=Channel.PRIVATE)

    def request(login: Credential) -> LocalRequest:
        return LocalRequest(terminal=terminal, session=login, request_id=uuid4())

    adapter = LocalAdapter("success")
    gateway = local_gateway(db, adapter)
    limits = ConversationSettings(conversation_max_messages=3, conversation_max_output_tokens=10)
    tokens = TokenEstimationSettings()
    chat = LocalChat(
        sessions,
        gateway=gateway,
        conversation_settings=limits,
        token_settings=tokens,
        clock=lambda: NOW,
    )

    async def reject(attempt: LocalRequest, history: UUID | None = None) -> None:
        before = await reservations(db)
        calls = len(adapter.requests)
        preparations = adapter.preparations.copy()
        with pytest.raises(AccessDenied, match="Acceso denegado"):
            await chat.send(attempt, content="Consulta bloqueada", conversation_id=history)
        assert before == await reservations(db)
        assert len(adapter.requests) == calls and adapter.preparations == preparations
        async with db.session() as session:
            assert (
                await session.scalar(
                    select(DenialRecord.id).where(DenialRecord.correlation == attempt.correlation())
                )
                is not None
            )

    a = await sessions.rotate(terminal, membership_id=first.id)
    async with sessions.private_request(request(a)) as profile:
        memory = MemoryService(SQLAlchemyMemoryRepository(db, profile=profile))
        assert not await memory.page()
        named_a = await memory.remember("nombre", "Alba")
        await memory.remember("deporte", "remo")
    first_request = request(a)
    first_turn = await chat.send(first_request, content="Mi proyecto es Faro")
    history = first_turn.turn.conversation_id
    await reject(first_request, history)

    b = await sessions.rotate(terminal, membership_id=second.id)
    await reject(request(a), history)
    await reject(request(b), history)
    async with sessions.private_request(request(b)) as profile:
        memory = MemoryService(SQLAlchemyMemoryRepository(db, profile=profile))
        assert not await memory.page()
        named_b = await memory.remember("nombre", "Bruno")
        assert named_a.version != named_b.version
        for version in (named_a.version, old.version):
            with pytest.raises(MemoryConflict):
                await memory.show(version)
            with pytest.raises(MemoryConflict):
                await memory.forget(version)

    second_turn = await chat.send(request(b), content="Mi proyecto es Delta")
    other = second_turn.turn.conversation_id
    assert other != history
    assert [m.content for m in adapter.requests[-1].messages] == ["Mi proyecto es Delta"]
    query = request(b)
    async with sessions.private_request(query) as profile:
        private = build_private_dialogue(
            profile,
            gateway=gateway,
            conversation_settings=limits,
            token_settings=tokens,
            clock=lambda: NOW,
        )
        with pytest.raises(TurnNotFoundError):
            await private.recovery.inspect(first_turn.turn.id)
        selector = await private.selective((), report=lambda _: None)
        adapter.answer = "1"
        await selector.submit(
            TurnCommand(
                request_id=query.request_id, conversation_id=other, content="¿Cómo me llamo?"
            )
        )
    technical, reply = adapter.requests[-2:]
    (classification,) = technical.messages
    assert json.loads(classification.content)["campos"] == {"1": "nombre"}
    assert "Bruno" not in classification.content
    assert "Bruno" in reply.messages[-1].content
    assert reply.messages[0].content == "Mi proyecto es Delta"
    for forbidden in ("Faro", "Alba", "Anterior", "clave_antigua", "deporte", "remo"):
        assert all(forbidden not in m.content for req in (technical, reply) for m in req.messages)

    guest = await sessions.rotate(terminal, membership_id=None)
    await reject(request(b), other)
    await reject(request(guest))
    await reject(request(guest), history)
    await reject(request(guest), other)
    again = await sessions.rotate(terminal, membership_id=first.id)
    await reject(request(again), history)
    async with sessions.private_request(request(again)) as profile:
        memory = MemoryService(SQLAlchemyMemoryRepository(db, profile=profile))
        assert await memory.find_keys(("nombre",)) == (named_a,)
        with pytest.raises(MemoryConflict):
            await memory.show(named_b.version)
    assert await legacy.show(old.version) == old
    await sessions.revoke_terminal(terminal.id)
    await reject(request(again))
    assert len(await reservations(db)) == len(adapter.requests) == 4
    async with db.session() as session:
        assert len((await session.scalars(select(DenialRecord.id))).all()) == 9


@pytest.mark.parametrize(
    "review", [False, True], ids=["revoke-during-selection", "rotate-before-save"]
)
async def test_interrupt_private_operation(db: Database, review: bool) -> None:
    first = Membership(id=uuid4(), household_id=uuid4(), person_id=uuid4(), active=True)
    second = replace(first, id=uuid4(), person_id=uuid4())
    for member in (first, second):
        await SQLAlchemyHouseholds(db).register(member)
    sessions = LocalSessions(db, clock=lambda: NOW)
    terminal = await sessions.enroll(first.household_id, channel=Channel.PRIVATE)
    login = await sessions.rotate(terminal, membership_id=first.id)
    request = LocalRequest(terminal=terminal, session=login, request_id=uuid4())

    class InterruptingAdapter(LocalAdapter):
        async def generate(
            self, target: ExecutionTarget, request: TextGenerationRequest
        ) -> TextGenerationResponse:
            result = await super().generate(target, request)
            if not review:
                await sessions.revoke_terminal(terminal.id)
            return result

    adapter = InterruptingAdapter("success")
    gateway = local_gateway(db, adapter)
    limits = ConversationSettings(conversation_max_messages=3, conversation_max_output_tokens=10)
    tokens = TokenEstimationSettings()
    async with sessions.private_request(replace(request, request_id=uuid4())) as profile:
        memory = MemoryService(SQLAlchemyMemoryRepository(db, profile=profile))
        await memory.remember("nombre", "Alba")
    text = "Me gusta nadar"
    chat = LocalChat(
        sessions,
        gateway=gateway,
        conversation_settings=limits,
        token_settings=tokens,
        clock=lambda: NOW,
    )
    original = None
    if review:
        original = await chat.send(replace(request, request_id=uuid4()), content=text)
    with pytest.raises(AccessDenied):
        async with sessions.private_request(request) as profile:
            private = build_private_dialogue(
                profile,
                gateway=gateway,
                conversation_settings=limits,
                token_settings=tokens,
                clock=lambda: NOW,
            )
            if review:
                adapter.answer = "1|deporte|nadar"
                assert original is not None
                private.learning.observe(original, text)
                (proposal,) = await private.learning.extract(request.request_id, approved=True)
                await sessions.rotate(terminal, membership_id=second.id)
                await private.learning.decide(proposal, confirmed=True)
            else:
                adapter.answer = "1"
                selected = await private.selective((), report=lambda _: None)
                history = await selected.create()
                await selected.submit(
                    TurnCommand(
                        request_id=request.request_id,
                        conversation_id=history.id,
                        content="¿Cómo me llamo?",
                    )
                )
            pytest.fail("La operación continuó después de perder el permiso.")
    expected = 2 if review else 1
    assert len(await reservations(db)) == len(adapter.requests) == expected
    assert all("Alba" not in m.content for req in adapter.requests for m in req.messages)
    async with db.session() as session:
        assert await session.scalar(select(MemoryOrigin)) is None
        assert (await session.scalars(select(MemoryRecord.key))).all() == ["nombre"]
        assert await session.scalar(select(DenialRecord.stage)) == "permission"
