from dataclasses import replace
from uuid import uuid4

import pytest
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.enums import RoutePurpose
from vaguito.modules.ai.domain.execution_errors import ExecutionAuthorizationError
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    MessageRole,
    TextGenerationRequest,
    TextMessage,
    TokenEstimate,
)
from vaguito.modules.ai.domain.routing import (
    CandidateAssessment,
    RoutingCandidate,
    RoutingRejectionReason,
    RoutingRequest,
)
from vaguito.modules.ai.domain.routing_authorization import RoutingAuthorization


def make_binding() -> tuple[RoutingAuthorization, ExecutionTarget]:
    provider = Provider(slug="test", display_name="Test", adapter="test")
    model = Model(provider_id=provider.id, external_id="test", display_name="Test")
    target = ExecutionTarget(provider=provider, model=model, catalog_revision=1)
    candidate = RoutingCandidate(
        route_id=uuid4(),
        provider_id=provider.id,
        model_id=model.id,
        provider_slug=provider.slug,
        external_id=model.external_id,
        priority=0,
        catalog_revision=1,
    )
    request = RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=TextGenerationRequest(
            messages=(TextMessage(role=MessageRole.USER, content="test"),),
            max_output_tokens=10,
        ),
    )
    assessment = CandidateAssessment(
        candidate=candidate, estimate=TokenEstimate(input_tokens=10, output_tokens=10)
    )
    return RoutingAuthorization.from_assessment(request, assessment), target


def test_binding_accepts_matching_target_and_estimate() -> None:
    binding, target = make_binding()
    binding.validate_target(target)
    binding.validate_estimate(binding.estimate)


def test_binding_rejects_changed_revision() -> None:
    binding, target = make_binding()
    with pytest.raises(ExecutionAuthorizationError):
        binding.validate_target(replace(target, catalog_revision=2))


def test_binding_rejects_changed_estimate_even_with_same_total() -> None:
    binding, _ = make_binding()
    with pytest.raises(ExecutionAuthorizationError):
        binding.validate_estimate(TokenEstimate(input_tokens=9, output_tokens=11))


def test_binding_rejects_ineligible_assessment() -> None:
    binding, _ = make_binding()
    request = RoutingRequest(
        purpose=binding.purpose,
        request=TextGenerationRequest(
            messages=(TextMessage(role=MessageRole.USER, content="test"),),
            max_output_tokens=10,
        ),
    )
    assessment = CandidateAssessment(
        candidate=binding.candidate,
        rejection_reasons=(RoutingRejectionReason.MODEL_DISABLED,),
    )
    with pytest.raises(ExecutionAuthorizationError):
        RoutingAuthorization.from_assessment(request, assessment)
