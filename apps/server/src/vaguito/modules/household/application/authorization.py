"""Resolve an authenticated binding and recheck it before a protected use."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from vaguito.modules.household.domain.access import Operation, Resource, permits
from vaguito.modules.household.domain.identity import Identity, valid_id


class AccessDenied(Exception):
    def __init__(self) -> None:
        super().__init__("Acceso denegado.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Binding:
    """From a trusted authenticator only, never directly from request parameters."""

    terminal_id: UUID
    session_id: UUID

    def __post_init__(self) -> None:
        valid_id(self.terminal_id)
        valid_id(self.session_id)


@dataclass(frozen=True, slots=True)
class Snapshot:
    identity: Identity
    resource: Resource


class AccessReader(Protocol):
    async def resolve(self, binding: Binding, resource_id: UUID) -> Snapshot | None:
        """Read authoritative metadata together, without loading protected content."""
        ...


@dataclass(frozen=True, slots=True, repr=False)
class CheckedAccess:
    binding: Binding
    operation: Operation
    snapshot: Snapshot


class Authorization:
    def __init__(self, reader: AccessReader, *, clock: Callable[[], datetime]) -> None:
        self._reader = reader
        self._clock = clock

    async def check(
        self, binding: Binding, resource_id: UUID, operation: Operation
    ) -> CheckedAccess:
        valid_id(resource_id)
        current = await self._reader.resolve(binding, resource_id)
        if (
            current is None
            or current.resource.id != resource_id
            or current.identity.terminal.id != binding.terminal_id
            or current.identity.session.id != binding.session_id
            or not permits(current.identity, current.resource, operation, now=self._clock())
        ):
            raise AccessDenied()
        return CheckedAccess(binding, operation, current)

    async def recheck(self, previous: CheckedAccess) -> None:
        current = await self.check(
            previous.binding, previous.snapshot.resource.id, previous.operation
        )
        if current != previous:
            raise AccessDenied()
