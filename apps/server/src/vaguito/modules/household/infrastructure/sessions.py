"""Local operator provisioning and authenticated, single-request private access."""

from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import Nullable, delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.household.application.authorization import AccessDenied, Binding
from vaguito.modules.household.application.credentials import Credential, LocalRequest
from vaguito.modules.household.domain.access import Operation
from vaguito.modules.household.domain.identity import (
    Channel,
    Household,
    Identity,
    Membership,
    Person,
    Session,
    Terminal,
    utc,
    valid_id,
)
from vaguito.modules.household.infrastructure.models import HouseholdRecord, MembershipRecord
from vaguito.modules.household.infrastructure.profile import PrivateProfile
from vaguito.modules.household.infrastructure.session_models import (
    AdmissionRecord,
    DenialRecord,
    SessionRecord,
    TerminalRecord,
)


def _now() -> datetime:
    return datetime.now(UTC)


def _stored(value: datetime) -> datetime:
    # SQLite drops the UTC offset on read. All writes use normalized UTC.
    return value.replace(tzinfo=UTC) if value.tzinfo is None else utc(value)


class _RequestIdentity:
    """Live metadata only. A profile cannot outlive its authenticated request."""

    def __init__(self, binding: Binding) -> None:
        self.binding = binding
        self.closed = False

    async def current(self, session: AsyncSession, binding: Binding) -> Identity | None:
        if self.closed or self.binding != binding:
            return None
        row = (
            await session.execute(
                select(TerminalRecord, SessionRecord, Nullable(MembershipRecord))
                .select_from(TerminalRecord)
                .join(SessionRecord, SessionRecord.terminal_id == TerminalRecord.id)
                .outerjoin(MembershipRecord, MembershipRecord.id == SessionRecord.membership_id)
                .where(
                    TerminalRecord.id == binding.terminal_id,
                    SessionRecord.id == binding.session_id,
                    TerminalRecord.revoked.is_(False),
                    SessionRecord.revoked.is_(False),
                )
                .execution_options(populate_existing=True)
            )
        ).one_or_none()
        if row is None:
            return None
        terminal, record, member = row
        home = Household(id=terminal.household_id)
        person = None
        membership = None
        if record.membership_id is not None:
            if member is None or member.household_id != home.id or not member.active:
                return None
            person = Person(id=member.person_id)
            membership = Membership(
                id=member.id, household_id=home.id, person_id=person.id, active=True
            )
        return Identity(
            home=home,
            person=person,
            membership=membership,
            terminal=Terminal(
                id=terminal.id,
                household_id=home.id,
                channel=Channel(terminal.channel),
                current_session_id=record.id,
                revoked=False,
            ),
            session=Session(
                id=record.id,
                terminal_id=terminal.id,
                household_id=home.id,
                membership_id=record.membership_id,
                issued_at=_stored(record.issued_at),
                expires_at=_stored(record.expires_at),
                revoked=False,
            ),
        )


class LocalSessions:
    """Only private_request accepts terminal requests. Other methods are operator-only."""

    def __init__(self, database: Database, *, clock: Callable[[], datetime] = _now) -> None:
        self._db = database
        self._clock = clock

    @asynccontextmanager
    async def _write(self) -> AsyncGenerator[AsyncSession]:
        async with self._db.session() as session, session.begin():
            await session.execute(text("BEGIN IMMEDIATE"))
            yield session

    async def enroll(self, household_id: UUID, *, channel: Channel) -> Credential:
        valid_id(household_id)
        if type(channel) is not Channel:
            raise ValueError("Invalid channel.")
        device = Credential.issue()
        async with self._write() as session:
            if await session.get(HouseholdRecord, household_id) is None:
                raise AccessDenied()
            session.add(
                TerminalRecord(
                    id=device.id,
                    household_id=household_id,
                    channel=channel.value,
                    verifier=device.verifier(),
                    revoked=False,
                )
            )
        return device

    async def rotate(
        self, terminal: Credential, *, membership_id: UUID | None, ttl_seconds: int = 900
    ) -> Credential:
        """Trusted local operator selects the member. None explicitly selects a guest."""
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= 3600:
            raise ValueError("Invalid session lifetime.")
        if membership_id is not None:
            valid_id(membership_id)
        new = Credential.issue()
        async with self._write() as session:
            device = await session.get(TerminalRecord, terminal.id)
            if device is None or device.revoked or not terminal.matches(device.verifier):
                raise AccessDenied()
            if membership_id is not None:
                member = await session.get(MembershipRecord, membership_id)
                if (
                    member is None
                    or not member.active
                    or member.household_id != device.household_id
                ):
                    raise AccessDenied()
            now = utc(self._clock())
            await self._end(session, terminal.id)
            session.add(
                SessionRecord(
                    id=new.id,
                    terminal_id=terminal.id,
                    membership_id=membership_id,
                    issued_at=now,
                    expires_at=now + timedelta(seconds=ttl_seconds),
                    verifier=new.verifier(),
                    revoked=False,
                )
            )
        return new

    @staticmethod
    async def _end(session: AsyncSession, terminal_id: UUID) -> None:
        await session.execute(
            update(SessionRecord)
            .where(SessionRecord.terminal_id == terminal_id, SessionRecord.revoked.is_(False))
            .values(revoked=True)
        )

    async def revoke_terminal(self, terminal_id: UUID) -> None:
        valid_id(terminal_id)
        async with self._write() as session:
            await session.execute(
                update(TerminalRecord).where(TerminalRecord.id == terminal_id).values(revoked=True)
            )
            await self._end(session, terminal_id)

    async def revoke_session(self, session_id: UUID) -> None:
        valid_id(session_id)
        async with self._write() as session:
            await session.execute(
                update(SessionRecord).where(SessionRecord.id == session_id).values(revoked=True)
            )

    async def _admit(
        self, request: LocalRequest, source: _RequestIdentity, *, probe: bool
    ) -> Identity:
        async with self._write() as session:
            now = utc(self._clock())
            device = await session.get(TerminalRecord, request.terminal.id)
            record = await session.get(SessionRecord, request.session.id)
            if (
                device is None
                or record is None
                or record.terminal_id != device.id
                or not request.terminal.matches(device.verifier)
                or not request.session.matches(record.verifier)
            ):
                raise AccessDenied()
            identity = await source.current(session, source.binding)
            if identity is None or not identity.active_at(now):
                raise AccessDenied()
            if probe:
                if identity.membership is not None:
                    raise _WrongScope()
            elif identity.membership is None or identity.terminal.channel is not Channel.PRIVATE:
                raise _WrongScope()
            # Expired credentials stay retired even after a backwards wall-clock adjustment.
            await session.execute(
                update(SessionRecord)
                .where(SessionRecord.revoked.is_(False), SessionRecord.expires_at <= now)
                .values(revoked=True)
                .execution_options(synchronize_session=False)
            )
            await session.execute(delete(AdmissionRecord).where(AdmissionRecord.expires_at <= now))
            digest = request.correlation()
            if await session.get(AdmissionRecord, digest) is not None:
                raise _Replay()
            session.add(AdmissionRecord(digest=digest, expires_at=identity.session.expires_at))
            return identity

    @asynccontextmanager
    async def _authorized(
        self, request: LocalRequest, *, probe: bool
    ) -> AsyncGenerator[tuple[_RequestIdentity, Identity]]:
        binding = Binding(terminal_id=request.terminal.id, session_id=request.session.id)
        source = _RequestIdentity(binding)
        stage = "authentication"
        try:
            identity = await self._admit(request, source, probe=probe)
            stage = "permission"
            yield source, identity
        except AccessDenied as error:
            if isinstance(error, _Replay):
                stage = "replay"
            elif isinstance(error, _WrongScope):
                stage = "permission"
            async with self._write() as session:
                session.add(
                    DenialRecord(
                        id=uuid4(),
                        correlation=request.correlation(),
                        stage=stage,
                        occurred_at=utc(self._clock()),
                    )
                )
            raise AccessDenied() from None
        finally:
            source.closed = True

    async def admit_probe(self, request: LocalRequest) -> None:
        """Consume a guest ping. Never expose a binding, profile or session secret."""
        async with self._authorized(request, probe=True):
            pass

    @asynccontextmanager
    async def private_request(self, request: LocalRequest) -> AsyncGenerator[PrivateProfile]:
        async with self._authorized(request, probe=False) as (source, identity):
            if identity.membership is None:
                raise AccessDenied()
            profile = await PrivateProfile.open(
                self._db,
                source=source,
                binding=source.binding,
                membership_id=identity.membership.id,
                clock=self._clock,
            )
            yield profile
            await profile.check(Operation.OUTPUT)


class _Replay(AccessDenied):
    pass


class _WrongScope(AccessDenied):
    pass
