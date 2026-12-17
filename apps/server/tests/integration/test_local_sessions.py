import asyncio
import sys
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import func, select, update
from test_conversation_turns_integration import NOW, LocalAdapter, LocalEstimator, seed
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.execution_registry import ExecutionRegistry
from vaguito.modules.ai.infrastructure.fallback_composition import build_fallback_gateway
from vaguito.modules.ai.infrastructure.fallback_settings import FallbackSettings
from vaguito.modules.ai.infrastructure.models.economics import AIUsageReservation
from vaguito.modules.ai.infrastructure.routing_settings import RoutingSettings
from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.infrastructure.local_chat import LocalChat
from vaguito.modules.conversation.infrastructure.turn_settings import ConversationSettings
from vaguito.modules.household.application.authorization import AccessDenied
from vaguito.modules.household.application.credentials import LocalRequest
from vaguito.modules.household.domain.access import Operation
from vaguito.modules.household.domain.identity import Channel, Membership
from vaguito.modules.household.infrastructure.models import MembershipRecord
from vaguito.modules.household.infrastructure.repository import SQLAlchemyHouseholds
from vaguito.modules.household.infrastructure.session_models import (
    AdmissionRecord,
    DenialRecord,
    SessionRecord,
    TerminalRecord,
)
from vaguito.modules.household.infrastructure.sessions import LocalSessions
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.infrastructure.repository import SQLAlchemyMemoryRepository

CONFIG = Path(__file__).resolve().parents[4] / "alembic.ini"


@pytest.fixture
async def db(migrated_database: None) -> AsyncIterator[Database]:
    database = Database(get_settings().database_url)
    try:
        yield database
    finally:
        await database.close()


async def setup(
    db: Database, *, channel: Channel = Channel.PRIVATE
) -> tuple[LocalSessions, Membership, LocalRequest]:
    sessions = LocalSessions(db, clock=lambda: NOW)
    member = Membership(id=uuid4(), person_id=uuid4(), household_id=uuid4(), active=True)
    await SQLAlchemyHouseholds(db).register(member)
    terminal = await sessions.enroll(member.household_id, channel=channel)
    login = await sessions.rotate(terminal, membership_id=member.id)
    return sessions, member, LocalRequest(terminal=terminal, session=login, request_id=uuid4())


async def denied(sessions: LocalSessions, request: LocalRequest) -> None:
    with pytest.raises(AccessDenied, match="Acceso denegado"):
        async with sessions.private_request(request):
            pytest.fail("Private operation reached")


async def test_verifiers_and_minimal_audit(db: Database) -> None:
    sessions, member, req = await setup(db)
    for field in ("terminal", "session"):
        bad = replace(req.terminal if field == "terminal" else req.session, secret=b"X" * 32)
        invalid = replace(req, terminal=bad) if field == "terminal" else replace(req, session=bad)
        await denied(sessions, invalid)
    other = await sessions.enroll(member.household_id, channel=Channel.PRIVATE)
    await denied(sessions, replace(req, terminal=other))
    async with sessions.private_request(req) as profile:
        assert profile.membership_id == member.id
    await denied(sessions, req)
    async with db.session() as session:
        terminal = await session.get(TerminalRecord, req.terminal.id)
        login = await session.get(SessionRecord, req.session.id)
        assert terminal and req.terminal.matches(terminal.verifier)
        assert login and req.session.matches(login.verifier)
        assert terminal.verifier != req.terminal.secret and login.verifier != req.session.secret
        rows = (await session.scalars(select(DenialRecord))).all()
        assert sorted(r.stage for r in rows) == ["authentication"] * 3 + ["replay"]
        assert all(r.correlation == req.correlation() for r in rows)
        assert set(DenialRecord.__table__.columns.keys()) == {
            "id",
            "correlation",
            "stage",
            "occurred_at",
        }
    for credential in (req.session, req.terminal):
        assert repr(credential.secret) not in repr(credential) + repr(req)


async def test_rotation_guest_and_cross_home(db: Database) -> None:
    sessions, member, req = await setup(db)
    other = replace(member, id=uuid4(), household_id=uuid4())
    await SQLAlchemyHouseholds(db).register(other)
    with pytest.raises(AccessDenied):
        await sessions.rotate(req.terminal, membership_id=other.id)
    async with sessions.private_request(req) as profile:
        memory = MemoryService(SQLAlchemyMemoryRepository(db, profile=profile))
        await memory.remember("nombre", "Ana")
    with pytest.raises(AccessDenied):
        await memory.page()
    guest = await sessions.rotate(req.terminal, membership_id=None)
    await denied(sessions, replace(req, request_id=uuid4()))
    await denied(sessions, replace(req, session=guest))
    login = await sessions.rotate(req.terminal, membership_id=member.id)
    async with sessions.private_request(replace(req, session=login, request_id=uuid4())) as fresh:
        (entry,) = await MemoryService(SQLAlchemyMemoryRepository(db, profile=fresh)).page()
        assert entry.value == "Ana"


async def test_shared_terminal_denied(db: Database) -> None:
    sessions, _, req = await setup(db, channel=Channel.SHARED)
    await denied(sessions, req)


async def test_expiry_and_inactive_member(db: Database) -> None:
    sessions, member, req = await setup(db)
    for ttl in (0, True, 3601):
        with pytest.raises(ValueError):
            await sessions.rotate(req.terminal, membership_id=member.id, ttl_seconds=ttl)
    await denied(LocalSessions(db, clock=lambda: NOW - timedelta(seconds=1)), req)
    async with LocalSessions(db, clock=lambda: NOW + timedelta(seconds=899)).private_request(req):
        pass
    await denied(
        LocalSessions(db, clock=lambda: NOW + timedelta(seconds=900)),
        replace(req, request_id=uuid4()),
    )
    async with db.session() as session, session.begin():
        await session.execute(update(MembershipRecord).values(active=False))
    await denied(sessions, replace(req, request_id=uuid4()))
    with pytest.raises(AccessDenied):
        await sessions.rotate(req.terminal, membership_id=member.id)


@pytest.mark.parametrize("device", [True, False])
async def test_revoked_in_flight_and_after_restart(db: Database, device: bool) -> None:
    sessions, member, req = await setup(db)
    with pytest.raises(AccessDenied):
        async with sessions.private_request(req) as profile:
            if device:
                await sessions.revoke_terminal(req.terminal.id)
            else:
                await sessions.revoke_session(req.session.id)
            await profile.check(Operation.READ)
            pytest.fail("Revoked request remained active")
    reopened = Database(get_settings().database_url)
    try:
        fresh = LocalSessions(reopened, clock=lambda: NOW)
        await denied(fresh, replace(req, request_id=uuid4()))
        if device:
            with pytest.raises(AccessDenied):
                await fresh.rotate(req.terminal, membership_id=member.id)
        else:
            assert await fresh.rotate(req.terminal, membership_id=member.id)
    finally:
        await reopened.close()


async def test_parallel_replay_and_history(db: Database) -> None:
    sessions, member, req = await setup(db)
    await seed(db, "success")
    adapter = LocalAdapter("success")
    registry = ExecutionRegistry(require_preflight=True)
    registry.register_text(adapter, prepare=adapter.prepare)
    gateway = build_fallback_gateway(
        db,
        registry=registry,
        estimator=LocalEstimator(),
        settings=RoutingSettings(ai_routing_max_candidates=10),
        fallback_settings=FallbackSettings(ai_fallback_max_attempts=2),
        clock=lambda: NOW,
        timeout_seconds=5,
    )
    chat = LocalChat(
        sessions,
        gateway=gateway,
        conversation_settings=ConversationSettings(
            conversation_max_messages=3, conversation_max_output_tokens=10
        ),
        token_settings=TokenEstimationSettings(),
        clock=lambda: NOW,
    )

    async def send() -> bool:
        try:
            await chat.send(req, content="Hola")
            return True
        except AccessDenied:
            return False

    assert sorted(await asyncio.gather(send(), send())) == [False, True]
    assert len(adapter.requests) == 1
    async with db.session() as session:
        assert await session.scalar(select(func.count()).select_from(AdmissionRecord)) == 1
        assert await session.scalar(select(func.count()).select_from(AIUsageReservation)) == 1
    next_request = replace(req, request_id=uuid4())
    response = await chat.send(next_request, content="Otro tema")
    login = await sessions.rotate(req.terminal, membership_id=member.id)
    with pytest.raises(AccessDenied):
        await chat.send(
            replace(req, session=login, request_id=uuid4()),
            content="Anterior",
            conversation_id=response.turn.conversation_id,
        )
    assert len(adapter.requests) == 2


async def test_failed_operation_is_not_replayed(db: Database) -> None:
    sessions, _, req = await setup(db)
    with pytest.raises(TimeoutError):
        async with sessions.private_request(req):
            raise TimeoutError
    await denied(LocalSessions(db, clock=lambda: NOW), req)


async def test_two_rotations_leave_only_one_current_session(db: Database) -> None:
    sessions, member, req = await setup(db)
    first, second = await asyncio.gather(
        sessions.rotate(req.terminal, membership_id=member.id),
        sessions.rotate(req.terminal, membership_id=member.id),
    )
    await denied(sessions, req)
    accepted = 0
    for login in (first, second):
        try:
            async with sessions.private_request(replace(req, session=login, request_id=uuid4())):
                accepted += 1
        except AccessDenied:
            pass
    assert accepted == 1


async def test_downgrade_does_not_strip_authentication(db: Database) -> None:
    sessions, member, req = await setup(db)
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "alembic",
        "-c",
        str(CONFIG),
        "downgrade",
        "c78f104a9de2",
        stderr=asyncio.subprocess.PIPE,
    )
    _, err = await asyncio.wait_for(process.communicate(), timeout=60)
    assert process.returncode and b"Downgrade blocked" in err
    async with sessions.private_request(req) as profile:
        assert profile.membership_id == member.id
