"""SQLite records for local authentication. Only verifier digests are persisted."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from vaguito.infrastructure.database.base import Base
from vaguito.modules.household.infrastructure.models import HouseholdRecord, MembershipRecord


class TerminalRecord(Base):
    __tablename__ = "household_terminals"
    __table_args__ = (
        CheckConstraint("channel IN ('private','shared')", name="channel"),
        CheckConstraint("length(verifier) = 32", name="verifier"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    household_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey(HouseholdRecord.id))
    channel: Mapped[str] = mapped_column(String(8))
    verifier: Mapped[bytes] = mapped_column(LargeBinary(32))
    revoked: Mapped[bool] = mapped_column(Boolean(create_constraint=True, name="revoked_flag"))


class SessionRecord(Base):
    __tablename__ = "household_sessions"
    __table_args__ = (
        CheckConstraint("expires_at > issued_at", name="interval"),
        CheckConstraint("length(verifier) = 32", name="verifier"),
        Index(
            "uq_household_current_session",
            "terminal_id",
            unique=True,
            sqlite_where=text("revoked = 0"),
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    terminal_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey(TerminalRecord.id))
    membership_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey(MembershipRecord.id))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verifier: Mapped[bytes] = mapped_column(LargeBinary(32))
    revoked: Mapped[bool] = mapped_column(Boolean(create_constraint=True, name="revoked_flag"))


class AdmissionRecord(Base):
    __tablename__ = "household_admissions"
    digest: Mapped[bytes] = mapped_column(LargeBinary(32), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class DenialRecord(Base):
    __tablename__ = "household_denials"
    __table_args__ = (
        CheckConstraint("stage IN ('authentication','replay','permission')", name="stage"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    correlation: Mapped[bytes] = mapped_column(LargeBinary(32))
    stage: Mapped[str] = mapped_column(String(16))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
