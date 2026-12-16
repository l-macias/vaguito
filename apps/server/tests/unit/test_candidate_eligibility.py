from uuid import UUID

import pytest
from vaguito.modules.ai.application.candidate_eligibility import CandidateEligibilityService
from vaguito.modules.ai.domain.enums import RoutePurpose
from vaguito.modules.ai.domain.inference import (
    MessageRole,
    TextGenerationRequest,
    TextMessage,
    TokenEstimate,
)
from vaguito.modules.ai.domain.routing import (
    CandidateAssessment,
    CandidateEligibilityEvaluator,
    RoutingCandidate,
    RoutingContractError,
    RoutingRejectionReason,
    RoutingRequest,
)
from vaguito.modules.ai.domain.technical_eligibility import TechnicalAssessment


class Technical:
    async def assess_many(
        self, request: RoutingRequest, candidates: tuple[RoutingCandidate, ...]
    ) -> tuple[TechnicalAssessment, ...]:
        return tuple(
            TechnicalAssessment(
                candidate=c,
                rejection_reasons=(RoutingRejectionReason.MODEL_DISABLED,),
                estimate=TokenEstimate(input_tokens=1, output_tokens=1),
            )
            for c in candidates
        )


class Economic:
    def __init__(self, *, corrupt: bool = False) -> None:
        self._corrupt = corrupt

    async def assess_many(
        self, request: RoutingRequest, technical: tuple[TechnicalAssessment, ...]
    ) -> tuple[CandidateAssessment, ...]:
        return tuple(
            CandidateAssessment(
                candidate=t.candidate,
                estimate=t.estimate,
                rejection_reasons=() if self._corrupt else t.rejection_reasons,
            )
            for t in technical
        )


def make_request() -> RoutingRequest:
    return RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=TextGenerationRequest(
            messages=(TextMessage(role=MessageRole.USER, content="test"),), max_output_tokens=1
        ),
    )


def candidate() -> RoutingCandidate:
    return RoutingCandidate(
        route_id=UUID(int=1),
        provider_id=UUID(int=2),
        model_id=UUID(int=3),
        provider_slug="fake",
        external_id="text",
        priority=0,
        catalog_revision=0,
    )


async def test_single_candidate_protocol_and_rejection() -> None:
    service: CandidateEligibilityEvaluator = CandidateEligibilityService(
        technical=Technical(), economic=Economic()
    )
    result = await service.assess(make_request(), candidate())
    assert not result.eligible
    assert result.rejection_reasons == (RoutingRejectionReason.MODEL_DISABLED,)


async def test_economics_cannot_remove_technical_rejection() -> None:
    service = CandidateEligibilityService(technical=Technical(), economic=Economic(corrupt=True))
    with pytest.raises(RoutingContractError, match="altered technical constraints"):
        await service.assess(make_request(), candidate())


async def test_empty_and_duplicate_candidates() -> None:
    service = CandidateEligibilityService(technical=Technical(), economic=Economic())
    assert await service.assess_many(make_request(), ()) == ()
    with pytest.raises(RoutingContractError, match="Duplicate"):
        await service.assess_many(make_request(), (candidate(), candidate()))
