from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.capabilities import CapabilityEvidence
from vaguito.modules.ai.domain.entities import Route
from vaguito.modules.ai.domain.inference import ExecutionTarget, TokenEstimate
from vaguito.modules.ai.domain.routing import (
    RoutingCandidate,
    RoutingContractError,
    RoutingRejectionReason,
    RoutingRequest,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RoutingSnapshot:
    """Internal read snapshot; not a public routing decision or authorization."""

    route: Route
    target: ExecutionTarget = field(repr=False)
    evidence: tuple[CapabilityEvidence, ...] = field(repr=False)

    def __post_init__(self) -> None:
        if self.route.model_id != self.target.model.id:
            raise RoutingContractError("Snapshot route does not belong to the model.")
        if any(item.model_id != self.target.model.id for item in self.evidence):
            raise RoutingContractError("Snapshot evidence does not belong to the model.")


def _require_instance(value: object, expected: type[object], message: str) -> None:
    if not isinstance(value, expected):
        raise RoutingContractError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class TechnicalAssessment:
    """Technical suitability only; economic eligibility is not established."""

    candidate: RoutingCandidate
    rejection_reasons: tuple[RoutingRejectionReason, ...] = ()
    estimate: TokenEstimate | None = None

    def __post_init__(self) -> None:
        _require_instance(self.candidate, RoutingCandidate, "Invalid routing candidate.")
        _require_instance(self.rejection_reasons, tuple, "Rejection reasons must be a tuple.")
        for reason in self.rejection_reasons:
            _require_instance(reason, RoutingRejectionReason, "Invalid rejection reason.")
        if len(set(self.rejection_reasons)) != len(self.rejection_reasons):
            raise RoutingContractError("Rejection reasons must be unique.")
        if self.estimate is not None:
            _require_instance(self.estimate, TokenEstimate, "Invalid token estimate.")
        if self.technically_eligible and self.estimate is None:
            raise RoutingContractError("Technically eligible candidates require an estimate.")

    @property
    def technically_eligible(self) -> bool:
        return not self.rejection_reasons


class RoutingSnapshotReader(Protocol):
    async def load_many(
        self,
        candidates: tuple[RoutingCandidate, ...],
    ) -> Mapping[UUID, RoutingSnapshot]: ...


class TechnicalEligibilityEvaluator(Protocol):
    async def assess_many(
        self,
        request: RoutingRequest,
        candidates: tuple[RoutingCandidate, ...],
    ) -> tuple[TechnicalAssessment, ...]: ...
