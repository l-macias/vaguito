from uuid import UUID

import pytest
from vaguito.modules.ai.application.ranking import PriorityRankingStrategy
from vaguito.modules.ai.domain.inference import TokenEstimate
from vaguito.modules.ai.domain.ranking import RankingStrategy
from vaguito.modules.ai.domain.routing import (
    CandidateAssessment,
    RoutingCandidate,
    RoutingContractError,
    RoutingRejectionReason,
)


def assessment(number: int, priority: int, *, rejected: bool = False) -> CandidateAssessment:
    return CandidateAssessment(
        candidate=RoutingCandidate(
            route_id=UUID(int=number),
            provider_id=UUID(int=100),
            model_id=UUID(int=1000 + number),
            provider_slug="test",
            external_id=f"model-{number}",
            priority=priority,
            catalog_revision=1,
        ),
        estimate=TokenEstimate(input_tokens=10, output_tokens=20),
        rejection_reasons=(RoutingRejectionReason.MODEL_DISABLED,) if rejected else (),
    )


def test_priority_and_uuid_order() -> None:
    strategy: RankingStrategy = PriorityRankingStrategy()
    first = assessment(1, 5)
    second = assessment(2, 5)
    preferred = assessment(3, 0)
    assert strategy.rank((second, first, preferred)) == (preferred, first, second)
    assert strategy.rank((preferred, second, first)) == (preferred, first, second)


def test_empty_ranking() -> None:
    assert PriorityRankingStrategy().rank(()) == ()


def test_rejected_candidate_is_not_rankable() -> None:
    with pytest.raises(RoutingContractError, match="eligible assessments"):
        PriorityRankingStrategy().rank((assessment(1, 0, rejected=True),))


def test_duplicate_route_is_not_rankable() -> None:
    with pytest.raises(RoutingContractError, match="Duplicate"):
        PriorityRankingStrategy().rank((assessment(1, 0), assessment(1, 2)))
