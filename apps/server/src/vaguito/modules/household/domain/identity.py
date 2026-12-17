"""Server-side identity facts. An identifier alone conveys no authority."""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from uuid import UUID


def valid_id(value: object) -> None:
    if not isinstance(value, UUID) or not value.int:
        raise ValueError("Expected a nonzero UUID.")


def utc(value: object) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Expected an aware timestamp.")
    return value.astimezone(UTC)


class Channel(Enum):
    PRIVATE = "private"
    SHARED = "shared"


@dataclass(frozen=True, slots=True, kw_only=True)
class Household:
    id: UUID

    def __post_init__(self) -> None:
        valid_id(self.id)


@dataclass(frozen=True, slots=True, kw_only=True)
class Person:
    id: UUID

    def __post_init__(self) -> None:
        valid_id(self.id)


@dataclass(frozen=True, slots=True, kw_only=True)
class Membership:
    id: UUID
    household_id: UUID
    person_id: UUID
    active: bool

    def __post_init__(self) -> None:
        valid_id(self.id)
        valid_id(self.household_id)
        valid_id(self.person_id)
        if type(self.active) is not bool:
            raise ValueError("Invalid membership state.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Terminal:
    id: UUID
    household_id: UUID
    current_session_id: UUID | None
    channel: Channel
    revoked: bool

    def __post_init__(self) -> None:
        valid_id(self.id)
        valid_id(self.household_id)
        if self.current_session_id is not None:
            valid_id(self.current_session_id)
        if type(self.revoked) is not bool or type(self.channel) is not Channel:
            raise ValueError("Invalid terminal state.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Session:
    id: UUID
    terminal_id: UUID
    household_id: UUID
    membership_id: UUID | None
    issued_at: datetime
    expires_at: datetime
    revoked: bool

    def __post_init__(self) -> None:
        valid_id(self.id)
        valid_id(self.terminal_id)
        valid_id(self.household_id)
        if self.membership_id is not None:
            valid_id(self.membership_id)
        object.__setattr__(self, "issued_at", utc(self.issued_at))
        object.__setattr__(self, "expires_at", utc(self.expires_at))
        if self.issued_at >= self.expires_at or type(self.revoked) is not bool:
            raise ValueError("Invalid session state.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Identity:
    """Current trusted snapshot. A guest has neither membership nor person."""

    home: Household
    terminal: Terminal
    session: Session
    membership: Membership | None
    person: Person | None

    def __post_init__(self) -> None:
        if (
            type(self.home) is not Household
            or type(self.terminal) is not Terminal
            or type(self.session) is not Session
        ):
            raise ValueError("Invalid identity.")
        if (
            self.session.household_id != self.home.id
            or self.terminal.household_id != self.home.id
            or self.session.terminal_id != self.terminal.id
        ):
            raise ValueError("Inconsistent terminal.")
        if self.session.membership_id is None:
            if self.membership is not None or self.person is not None:
                raise ValueError("Invalid guest.")
        elif (
            not isinstance(self.membership, Membership)
            or not isinstance(self.person, Person)
            or self.membership.id != self.session.membership_id
            or self.membership.household_id != self.home.id
            or self.membership.person_id != self.person.id
        ):
            raise ValueError("Inconsistent membership.")

    def active_at(self, now: datetime) -> bool:
        return (
            not self.terminal.revoked
            and not self.session.revoked
            and self.terminal.current_session_id == self.session.id
            and self.session.issued_at <= utc(now) < self.session.expires_at
            and (self.membership is None or self.membership.active)
        )
