from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from vaguito.modules.ai.domain.ranking import BatchedCandidateEligibilityEvaluator, RankingStrategy
from vaguito.modules.ai.domain.routing import (
    CandidateAssessment,
    RoutingCandidateSource,
    RoutingContractError,
    RoutingDecision,
    RoutingRequest,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


class DynamicModelRouter:
    """Discover, assess and rank candidates without authorizing execution."""

    def __init__(
        self,
        *,
        candidates: RoutingCandidateSource,
        eligibility: BatchedCandidateEligibilityEvaluator,
        ranking: RankingStrategy,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._candidates = candidates
        self._eligibility = eligibility
        self._ranking = ranking
        self._clock = clock

    async def select(self, request: RoutingRequest) -> RoutingDecision:
        candidates = await self._candidates.discover(request)
        if len({candidate.route_id for candidate in candidates}) != len(candidates):
            raise RoutingContractError("Duplicate discovered route identifiers.")

        assessments = await self._eligibility.assess_many(request, candidates) if candidates else ()
        if tuple(item.candidate for item in assessments) != candidates:
            raise RoutingContractError(
                "Eligibility assessments do not match discovered candidates."
            )

        eligible = tuple(item for item in assessments if item.eligible)
        rejected = tuple(item for item in assessments if not item.eligible)
        ranked = self._ranking.rank(eligible) if eligible else ()
        expected: dict[UUID, CandidateAssessment] = {
            item.candidate.route_id: item for item in eligible
        }
        if len(ranked) != len(expected):
            raise RoutingContractError("Ranking changed the eligible candidate collection.")
        seen: set[UUID] = set()
        for item in ranked:
            route_id = item.candidate.route_id
            if route_id in seen or expected.get(route_id) != item:
                raise RoutingContractError("Ranking changed the eligible candidate collection.")
            seen.add(route_id)

        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise RoutingContractError("Routing requires a timezone-aware clock.")
        return RoutingDecision(
            evaluated_at=now.astimezone(UTC),
            assessments=ranked + rejected,
            selected_route_id=ranked[0].candidate.route_id if ranked else None,
        )
