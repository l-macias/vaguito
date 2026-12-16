from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    ExecutionMode,
    UsageRequest,
    UsageReservation,
)
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.execution_errors import ExecutionError
from vaguito.modules.ai.domain.inference import ExecutionTarget
from vaguito.modules.ai.domain.routing_authorization import RoutingAuthorization


class DuplicateExecutionError(ExecutionError):
    """The execution identifier has already been used."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthorizedExecution:
    request_id: UUID
    target: ExecutionTarget
    usage: UsageRequest
    routing: RoutingAuthorization | None = None

    def __post_init__(self) -> None:
        if self.request_id.int == 0:
            raise DomainValidationError("Execution identifier cannot be empty.")

        if self.usage.operation != EconomicOperation.GENERATE_CONTENT:
            raise DomainValidationError("Unsupported authorized execution operation.")

        if self.routing is not None:
            if self.usage.mode != ExecutionMode.INFERENCE:
                raise DomainValidationError("Routing is only supported for inference.")
            self.routing.validate_target(self.target)
            if self.usage.estimated_tokens != self.routing.estimate.total_tokens:
                raise DomainValidationError("Routing estimate does not match usage reservation.")


class AuthorizedExecutionRepository(Protocol):
    """Transactional execution repository.

    reserve_authorized must propagate QuotaExceeded or ExecutionAuthorizationError
    only after rollback is confirmed. Uncertain commit or rollback outcomes must
    propagate a different, terminal error. The fallback observer relies on this
    contract; arbitrary repository implementations must preserve it.
    """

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
