from uuid import UUID

from sqlalchemy import Boolean, ForeignKey, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from vaguito.infrastructure.database.base import Base


class HouseholdRecord(Base):
    __tablename__ = "households"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)


class PersonRecord(Base):
    __tablename__ = "people"
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)


class MembershipRecord(Base):
    __tablename__ = "household_memberships"
    __table_args__ = (UniqueConstraint("household_id", "person_id"),)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    household_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("households.id"))
    person_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("people.id"))
    active: Mapped[bool] = mapped_column(Boolean(create_constraint=True, name="active_flag"))
