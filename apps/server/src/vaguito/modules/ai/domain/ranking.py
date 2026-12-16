from typing import Protocol

from vaguito.modules.ai.domain.routing import CandidateAssessment, RoutingCandidate, RoutingRequest


class BatchedCandidateEligibilityEvaluator(Protocol):
    async def assess_many(
        self, request: RoutingRequest, candidates: tuple[RoutingCandidate, ...]
    ) -> tuple[CandidateAssessment, ...]: ...


class RankingStrategy(Protocol):
    """Order eligible assessments without modifying or dropping them."""

    def rank(
        self, assessments: tuple[CandidateAssessment, ...]
    ) -> tuple[CandidateAssessment, ...]: ...
