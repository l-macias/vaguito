from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.economics import EconomicPolicy, QuotaConsumption, QuotaGroup
from vaguito.modules.ai.domain.routing import CandidateAssessment, RoutingCandidate, RoutingRequest
from vaguito.modules.ai.domain.technical_eligibility import TechnicalAssessment


@dataclass(frozen=True, slots=True, kw_only=True)
class EconomicSnapshot:
    candidate: RoutingCandidate
    route_enabled: bool
    purpose: str
    provider_enabled: bool
    model_enabled: bool
    model_available: bool
    policy: EconomicPolicy | None = field(repr=False)
    group: QuotaGroup | None
    consumption: QuotaConsumption
    stale_dispatch: bool
    coordination_available: bool
    last_economic_at: datetime | None


class RoutingEconomicReader(Protocol):
    async def load_many(
        self,
        candidates: tuple[RoutingCandidate, ...],
        evaluated_at: datetime,
    ) -> Mapping[UUID, EconomicSnapshot]: ...


class EconomicEligibilityEvaluator(Protocol):
    async def assess_many(
        self,
        request: RoutingRequest,
        technical: tuple[TechnicalAssessment, ...],
    ) -> tuple[CandidateAssessment, ...]: ...
