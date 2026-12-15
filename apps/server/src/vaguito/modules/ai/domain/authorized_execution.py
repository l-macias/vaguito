from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    UsageRequest,
    UsageReservation,
)
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.execution_errors import ExecutionError
from vaguito.modules.ai.domain.inference import ExecutionTarget


class DuplicateExecutionError(ExecutionError):
    """The execution identifier has already been used."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthorizedExecution:
    request_id: UUID
    target: ExecutionTarget
    usage: UsageRequest

    def __post_init__(self) -> None:
        if self.request_id.int == 0:
            raise DomainValidationError("Execution identifier cannot be empty.")

        if self.usage.operation != EconomicOperation.GENERATE_CONTENT:
            raise DomainValidationError("Unsupported authorized execution operation.")


class AuthorizedExecutionRepository(Protocol):
    async def reserve_authorized(
        self,
        execution: AuthorizedExecution,
    ) -> UsageReservation: ...

    async def dispatch_authorized(
        self,
        execution: AuthorizedExecution,
    ) -> UsageReservation: ...

    async def finalize(
        self,
        reservation_id: UUID,
        actual_tokens: int | None,
    ) -> UsageReservation: ...

    async def cancel(
        self,
        reservation_id: UUID,
    ) -> UsageReservation: ...
