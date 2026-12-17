"""Pure, default-deny policy for scoped resources."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID

from vaguito.modules.household.domain.identity import Channel, Identity, valid_id


class Scope(Enum):
    PERSONAL = "personal"
    SHARED = "shared"
    LEGACY = "legacy"


class Operation(Enum):
    READ = "read"
    CHANGE = "change"
    DELETE = "delete"
    LEARN = "learn"
    OUTPUT = "output"
    CONTROL = "control"


@dataclass(frozen=True, slots=True, kw_only=True)
class Boundary:
    """A namespace, not a credential. Use as part of every storage lookup."""

    scope: Scope
    household_id: UUID | None
    owner_id: UUID | None

    def __post_init__(self) -> None:
        if type(self.scope) is not Scope:
            raise ValueError("Unknown scope.")
        if self.scope is Scope.LEGACY:
            if self.household_id is not None or self.owner_id is not None:
                raise ValueError("Legacy data must be unassigned.")
            return
        valid_id(self.household_id)
        if self.scope is Scope.PERSONAL:
            valid_id(self.owner_id)
        elif self.owner_id is not None:
            raise ValueError("Shared data has no personal owner.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Resource:
    """Loaded by the server. Shared permissions apply to this resource only."""

    id: UUID
    boundary: Boundary
    shared_permissions: frozenset[Operation] = frozenset()

    def __post_init__(self) -> None:
        valid_id(self.id)
        if type(self.boundary) is not Boundary or type(self.shared_permissions) is not frozenset:
            raise ValueError("Invalid resource.")
        if self.shared_permissions and (
            self.boundary.scope is not Scope.SHARED
            or not self.shared_permissions.issubset(
                {Operation.READ, Operation.OUTPUT, Operation.CONTROL}
            )
        ):
            raise ValueError("Invalid shared permissions.")


def permits(identity: Identity, resource: Resource, operation: Operation, *, now: datetime) -> bool:
    boundary = resource.boundary
    if (
        type(operation) is not Operation
        or not identity.active_at(now)
        or identity.person is None
        or identity.home.id != boundary.household_id
    ):
        return False
    if boundary.scope is Scope.SHARED:
        return operation in resource.shared_permissions
    return (
        boundary.scope is Scope.PERSONAL
        and boundary.owner_id == identity.person.id
        and identity.terminal.channel is Channel.PRIVATE
        and operation
        in {Operation.READ, Operation.CHANGE, Operation.DELETE, Operation.LEARN, Operation.OUTPUT}
    )
