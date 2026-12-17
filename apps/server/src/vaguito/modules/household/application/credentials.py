"""Opaque local credentials. Never pass secrets in argv or log them."""

from dataclasses import dataclass, field
from hashlib import sha256
from secrets import compare_digest, token_bytes
from uuid import UUID, uuid4

from vaguito.modules.household.domain.identity import valid_id


@dataclass(frozen=True, slots=True, repr=False)
class Credential:
    id: UUID
    secret: bytes = field(repr=False)

    def __post_init__(self) -> None:
        valid_id(self.id)
        if type(self.secret) is not bytes or len(self.secret) != 32:
            raise ValueError("Invalid credential.")

    @classmethod
    def issue(cls) -> "Credential":
        return cls(uuid4(), token_bytes(32))

    def verifier(self) -> bytes:
        return sha256(self.secret).digest()

    def matches(self, expected: bytes) -> bool:
        return compare_digest(self.verifier(), expected)


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class LocalRequest:
    terminal: Credential
    session: Credential
    request_id: UUID

    def __post_init__(self) -> None:
        valid_id(self.request_id)
        if type(self.terminal) is not Credential or type(self.session) is not Credential:
            raise ValueError("Invalid credentials.")

    def correlation(self) -> bytes:
        return sha256(self.session.id.bytes + self.request_id.bytes).digest()
