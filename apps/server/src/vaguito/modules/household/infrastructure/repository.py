"""Internal provisioning. No public enrollment or authentication here."""

from uuid import UUID

from sqlalchemy.exc import IntegrityError

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.household.domain.identity import Membership, valid_id
from vaguito.modules.household.infrastructure.models import (
    HouseholdRecord,
    MembershipRecord,
    PersonRecord,
)


class MembershipConflict(Exception):
    """Conflicting identity or duplicate membership."""


class SQLAlchemyHouseholds:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def register(self, member: Membership) -> None:
        """Create missing identities and link once, never reactivate implicitly."""
        try:
            async with self._database.session() as session, session.begin():
                if await session.get(HouseholdRecord, member.household_id) is None:
                    session.add(HouseholdRecord(id=member.household_id))
                if await session.get(PersonRecord, member.person_id) is None:
                    session.add(PersonRecord(id=member.person_id))
                await session.flush()
                session.add(
                    MembershipRecord(
                        id=member.id,
                        household_id=member.household_id,
                        person_id=member.person_id,
                        active=member.active,
                    )
                )
        except IntegrityError:
            raise MembershipConflict("No se pudo registrar la pertenencia.") from None

    async def get(self, membership_id: UUID) -> Membership | None:
        valid_id(membership_id)
        async with self._database.session() as session:
            row = await session.get(MembershipRecord, membership_id)
            if row is None:
                return None
            return Membership(
                id=row.id, household_id=row.household_id, person_id=row.person_id, active=row.active
            )
