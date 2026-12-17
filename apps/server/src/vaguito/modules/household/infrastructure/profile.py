"""Bind a private profile to a trusted session inside the current SQL transaction."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.household.application.authorization import (
    AccessDenied,
    Authorization,
    Binding,
    CheckedAccess,
    Snapshot,
)
from vaguito.modules.household.domain.access import Boundary, Operation, Resource, Scope
from vaguito.modules.household.domain.identity import Identity
from vaguito.modules.household.infrastructure.models import MembershipRecord


class IdentitySource(Protocol):
    """Trusted server adapter. Never construct identities from client claims."""

    async def current(self, session: AsyncSession, binding: Binding) -> Identity | None: ...


@dataclass(frozen=True, slots=True)
class _ProfileReader:
    session: AsyncSession
    source: IdentitySource

    async def resolve(self, binding: Binding, resource_id: UUID) -> Snapshot | None:
        identity = await self.source.current(self.session, binding)
        if identity is None or identity.membership is None or identity.person is None:
            return None
        member = identity.membership
        if member.id != resource_id:
            return None
        stored = await self.session.scalar(
            select(MembershipRecord.id).where(
                MembershipRecord.id == resource_id,
                MembershipRecord.household_id == identity.home.id,
                MembershipRecord.person_id == identity.person.id,
                MembershipRecord.active.is_(True),
            )
        )
        if stored is None:
            return None
        boundary = Boundary(
            scope=Scope.PERSONAL, household_id=identity.home.id, owner_id=identity.person.id
        )
        return Snapshot(identity, Resource(id=resource_id, boundary=boundary))


@dataclass(frozen=True, slots=True, repr=False)
class PrivateProfile:
    database: Database
    source: IdentitySource
    clock: Callable[[], datetime]
    _initial: CheckedAccess

    @classmethod
    async def open(
        cls,
        database: Database,
        *,
        source: IdentitySource,
        binding: Binding,
        membership_id: UUID,
        clock: Callable[[], datetime],
    ) -> "PrivateProfile":
        async with database.session() as session, session.begin():
            auth = Authorization(_ProfileReader(session, source), clock=clock)
            initial = await auth.check(binding, membership_id, Operation.READ)
            return cls(database, source, clock, initial)

    @property
    def membership_id(self) -> UUID:
        return self._initial.snapshot.resource.id

    @property
    def session_id(self) -> UUID:
        return self._initial.binding.session_id

    @property
    def boundary(self) -> Boundary:
        return self._initial.snapshot.resource.boundary

    async def require(self, session: AsyncSession, operation: Operation) -> None:
        auth = Authorization(_ProfileReader(session, self.source), clock=self.clock)
        expected = self._initial
        current = await auth.check(expected.binding, expected.snapshot.resource.id, operation)
        if current.snapshot != expected.snapshot:
            raise AccessDenied()

    async def check(self, operation: Operation) -> None:
        async with self.database.session() as session, session.begin():
            await self.require(session, operation)
