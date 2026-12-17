import asyncio
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from test_conversation_turns_integration import NOW
from test_local_sessions import setup
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.infrastructure.models.economics import AIUsageReservation
from vaguito.modules.conversation.infrastructure.models import ConversationRecord
from vaguito.modules.household.application.authorization import AccessDenied
from vaguito.modules.household.application.credentials import Credential
from vaguito.modules.household.domain.identity import Channel
from vaguito.modules.household.infrastructure.session_models import AdmissionRecord, DenialRecord
from vaguito.modules.household.infrastructure.sessions import LocalSessions
from vaguito.modules.terminal.application.probe import exchange
from vaguito.modules.terminal.domain.probe import InvalidProbe, ping, verify_reply


@pytest.mark.parametrize("channel", [Channel.PRIVATE, Channel.SHARED])
async def test_guest_only_probe(migrated_database: None, channel: Channel) -> None:
    db = Database(get_settings().database_url)
    try:
        sessions, _, member = await setup(db, channel=channel)
        with pytest.raises(AccessDenied):
            await exchange(sessions, member, ping(member.request_id))
        guest = await sessions.rotate(member.terminal, membership_id=None)
        request = replace(member, session=guest, request_id=uuid4())
        frame = ping(request.request_id)
        with pytest.raises(InvalidProbe):
            await exchange(sessions, request, ping(uuid4()))
        for invalid in (
            replace(request, terminal=Credential.issue()),
            replace(request, session=replace(guest, secret=b"x" * 32)),
        ):
            with pytest.raises(AccessDenied):
                await exchange(sessions, invalid, frame)
        with pytest.raises(AccessDenied):
            async with sessions.private_request(request):
                pytest.fail("Guest received a private profile")

        async def send() -> bool:
            try:
                verify_reply(await exchange(sessions, request, frame), request.request_id)
                return True
            except AccessDenied:
                return False

        assert sorted(await asyncio.gather(send(), send())) == [False, True]
        reopened = LocalSessions(db, clock=lambda: NOW)
        with pytest.raises(AccessDenied):
            await exchange(reopened, request, frame)
        fresh = replace(request, request_id=uuid4())
        verify_reply(await exchange(reopened, fresh, ping(fresh.request_id)), fresh.request_id)
        expired = LocalSessions(db, clock=lambda: NOW + timedelta(minutes=15))
        another = replace(request, request_id=uuid4())
        with pytest.raises(AccessDenied):
            await exchange(expired, another, ping(another.request_id))
        await sessions.revoke_terminal(request.terminal.id)
        with pytest.raises(AccessDenied):
            await exchange(sessions, another, ping(another.request_id))
        async with db.session() as session:
            assert await session.scalar(select(func.count()).select_from(AdmissionRecord)) == 2
            assert await session.scalar(select(func.count()).select_from(AIUsageReservation)) == 0
            assert await session.scalar(select(func.count()).select_from(ConversationRecord)) == 0
            assert set(await session.scalars(select(DenialRecord.stage))) == {
                "permission",
                "authentication",
                "replay",
            }
    finally:
        await db.close()
