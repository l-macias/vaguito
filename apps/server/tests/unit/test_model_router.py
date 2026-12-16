from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

import pytest
from vaguito.modules.ai.application.model_router import DynamicModelRouter
from vaguito.modules.ai.application.ranking import PriorityRankingStrategy
from vaguito.modules.ai.domain.enums import RoutePurpose
from vaguito.modules.ai.domain.inference import (
    MessageRole,
    TextGenerationRequest,
    TextMessage,
    TokenEstimate,
)
from vaguito.modules.ai.domain.routing import (
    CandidateAssessment,
    ModelRouter,
    RoutingCandidate,
    RoutingContractError,
    RoutingRejectionReason,
    RoutingRequest,
)

NOW = datetime(2026, 12, 16, tzinfo=UTC)


def request() -> RoutingRequest:
    return RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=TextGenerationRequest(
            messages=(TextMessage(role=MessageRole.USER, content="test"),),
            max_output_tokens=10,
        ),
    )


def candidate(number: int, priority: int) -> RoutingCandidate:
    return RoutingCandidate(
        route_id=UUID(int=number),
        provider_id=UUID(int=100),
        model_id=UUID(int=1000 + number),
        provider_slug="test",
        external_id=f"model-{number}",
        priority=priority,
        catalog_revision=1,
    )


def eligible(item: RoutingCandidate) -> CandidateAssessment:
    return CandidateAssessment(
        candidate=item, estimate=TokenEstimate(input_tokens=10, output_tokens=10)
    )


class Source:
    def __init__(self, items: tuple[RoutingCandidate, ...]) -> None:
        self.items = items
        self.calls = 0

    async def discover(self, request: RoutingRequest) -> tuple[RoutingCandidate, ...]:
        self.calls += 1
        return self.items


class Evaluator:
    def __init__(self, items: tuple[CandidateAssessment, ...]) -> None:
        self.items = items
        self.calls = 0

    async def assess_many(
        self, request: RoutingRequest, candidates: tuple[RoutingCandidate, ...]
    ) -> tuple[CandidateAssessment, ...]:
        self.calls += 1
        return self.items


class FixedRanking:
    def __init__(self, items: tuple[CandidateAssessment, ...]) -> None:
        self.items = items
        self.calls = 0

    def rank(self, assessments: tuple[CandidateAssessment, ...]) -> tuple[CandidateAssessment, ...]:
        self.calls += 1
        return self.items


async def test_selects_best_and_preserves_rejections_in_one_batch() -> None:
    a, b, c = candidate(1, 0), candidate(2, 2), candidate(3, 1)
    rejected = CandidateAssessment(
        candidate=a, rejection_reasons=(RoutingRejectionReason.QUOTA_EXCEEDED,)
    )
    source = Source((a, b, c))
    evaluator = Evaluator((rejected, eligible(b), eligible(c)))
    router: ModelRouter = DynamicModelRouter(
        candidates=source,
        eligibility=evaluator,
        ranking=PriorityRankingStrategy(),
        clock=lambda: NOW,
    )
    decision = await router.select(request())
    assert decision.selected_route_id == c.route_id
    assert decision.assessments == (eligible(c), eligible(b), rejected)
    assert decision.rejected_assessments == (rejected,)
    assert decision.evaluated_at == NOW
    assert source.calls == evaluator.calls == 1


async def test_empty_discovery_skips_evaluation_and_ranking() -> None:
    evaluator, ranking = Evaluator(()), FixedRanking(())
    router = DynamicModelRouter(candidates=Source(()), eligibility=evaluator, ranking=ranking)
    decision = await router.select(request())
    assert not decision.has_selection
    assert decision.assessments == ()
    assert evaluator.calls == ranking.calls == 0


async def test_all_rejected_skips_ranking() -> None:
    item = candidate(1, 0)
    rejected = CandidateAssessment(
        candidate=item, rejection_reasons=(RoutingRejectionReason.MODEL_DISABLED,)
    )
    ranking = FixedRanking(())
    router = DynamicModelRouter(
        candidates=Source((item,)), eligibility=Evaluator((rejected,)), ranking=ranking
    )
    decision = await router.select(request())
    assert not decision.has_selection
    assert decision.assessments == (rejected,)
    assert ranking.calls == 0


async def test_duplicate_discovery_fails_before_evaluation() -> None:
    item = candidate(1, 0)
    evaluator = Evaluator(())
    router = DynamicModelRouter(
        candidates=Source((item, item)), eligibility=evaluator, ranking=FixedRanking(())
    )
    with pytest.raises(RoutingContractError, match="Duplicate discovered"):
        await router.select(request())
    assert evaluator.calls == 0


@pytest.mark.parametrize("kind", ["missing", "duplicate", "foreign", "changed", "reordered"])
async def test_inconsistent_evaluation_fails_closed(kind: str) -> None:
    a, b = candidate(1, 0), candidate(2, 1)
    first, second = eligible(a), eligible(b)
    match kind:
        case "missing":
            items = (first,)
        case "duplicate":
            items = (first, first)
        case "foreign":
            items = (first, eligible(candidate(3, 2)))
        case "changed":
            items = (first, eligible(replace(b, catalog_revision=2)))
        case "reordered":
            items = (second, first)
        case _:
            raise AssertionError(kind)
    router = DynamicModelRouter(
        candidates=Source((a, b)), eligibility=Evaluator(items), ranking=FixedRanking(())
    )
    with pytest.raises(RoutingContractError, match="do not match"):
        await router.select(request())


@pytest.mark.parametrize("kind", ["missing", "duplicate", "foreign", "modified", "rejected"])
async def test_invalid_ranking_cannot_change_eligibility(kind: str) -> None:
    a, b = candidate(1, 0), candidate(2, 1)
    first, second = eligible(a), eligible(b)
    match kind:
        case "missing":
            items = (first,)
        case "duplicate":
            items = (first, first)
        case "foreign":
            items = (first, eligible(candidate(3, 2)))
        case "modified":
            items = (
                first,
                replace(second, estimate=TokenEstimate(input_tokens=20, output_tokens=10)),
            )
        case "rejected":
            items = (
                first,
                replace(second, rejection_reasons=(RoutingRejectionReason.QUOTA_EXCEEDED,)),
            )
        case _:
            raise AssertionError(kind)
    router = DynamicModelRouter(
        candidates=Source((a, b)),
        eligibility=Evaluator((first, second)),
        ranking=FixedRanking(items),
    )
    with pytest.raises(RoutingContractError, match="Ranking changed"):
        await router.select(request())


async def test_alternative_strategy_is_respected() -> None:
    a, b = candidate(1, 0), candidate(2, 1)
    first, second = eligible(a), eligible(b)
    router = DynamicModelRouter(
        candidates=Source((a, b)),
        eligibility=Evaluator((first, second)),
        ranking=FixedRanking((second, first)),
    )
    assert (await router.select(request())).selected_route_id == b.route_id


async def test_clock_is_normalized_to_utc() -> None:
    router = DynamicModelRouter(
        candidates=Source(()),
        eligibility=Evaluator(()),
        ranking=FixedRanking(()),
        clock=lambda: NOW.astimezone(timezone(timedelta(hours=-3))),
    )
    assert (await router.select(request())).evaluated_at.tzinfo is UTC


async def test_naive_clock_fails() -> None:
    router = DynamicModelRouter(
        candidates=Source(()),
        eligibility=Evaluator(()),
        ranking=FixedRanking(()),
        clock=lambda: NOW.replace(tzinfo=None),
    )
    with pytest.raises(RoutingContractError, match="timezone-aware"):
        await router.select(request())


async def test_infrastructure_failure_is_not_empty_selection() -> None:
    class BrokenSource:
        async def discover(self, request: RoutingRequest) -> tuple[RoutingCandidate, ...]:
            raise RuntimeError("storage unavailable")

    router = DynamicModelRouter(
        candidates=BrokenSource(), eligibility=Evaluator(()), ranking=FixedRanking(())
    )
    with pytest.raises(RuntimeError, match="storage unavailable"):
        await router.select(request())
