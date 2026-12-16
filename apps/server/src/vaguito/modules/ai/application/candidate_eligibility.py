from vaguito.modules.ai.domain.economic_eligibility import EconomicEligibilityEvaluator
from vaguito.modules.ai.domain.routing import (
    CandidateAssessment,
    RoutingCandidate,
    RoutingContractError,
    RoutingRequest,
)
from vaguito.modules.ai.domain.technical_eligibility import TechnicalEligibilityEvaluator


class CandidateEligibilityService:
    """Compose technical and economic evaluation without authorizing execution."""

    def __init__(
        self, *, technical: TechnicalEligibilityEvaluator, economic: EconomicEligibilityEvaluator
    ) -> None:
        self._technical = technical
        self._economic = economic

    async def assess(
        self, request: RoutingRequest, candidate: RoutingCandidate
    ) -> CandidateAssessment:
        return (await self.assess_many(request, (candidate,)))[0]

    async def assess_many(
        self, request: RoutingRequest, candidates: tuple[RoutingCandidate, ...]
    ) -> tuple[CandidateAssessment, ...]:
        if len({candidate.route_id for candidate in candidates}) != len(candidates):
            raise RoutingContractError("Duplicate candidate route identifiers.")
        if not candidates:
            return ()
        technical = await self._technical.assess_many(request, candidates)
        if tuple(item.candidate for item in technical) != candidates:
            raise RoutingContractError("Technical assessments do not match candidates.")
        assessments = await self._economic.assess_many(request, technical)
        if tuple(item.candidate for item in assessments) != candidates:
            raise RoutingContractError("Economic assessments do not match candidates.")
        for before, after in zip(technical, assessments, strict=True):
            if (
                not set(before.rejection_reasons).issubset(after.rejection_reasons)
                or before.estimate != after.estimate
            ):
                raise RoutingContractError("Economic assessment altered technical constraints.")
        return assessments
