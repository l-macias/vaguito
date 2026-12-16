from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from typing import cast
from uuid import UUID

import pytest
from vaguito.modules.ai.domain.enums import ModelCapability, RoutePurpose
from vaguito.modules.ai.domain.inference import (
    MessageRole,
    TextGenerationRequest,
    TextMessage,
    TokenEstimate,
)
from vaguito.modules.ai.domain.routing import (
    CandidateAssessment,
    RoutingCandidate,
    RoutingContractError,
    RoutingDecision,
    RoutingRejectionReason,
    RoutingRequest,
)


def make_text_request() -> TextGenerationRequest:
    return TextGenerationRequest(
        messages=(
            TextMessage(
                role=MessageRole.USER,
                content="Hello Vaguito",
            ),
        ),
        max_output_tokens=128,
    )


def make_routing_request() -> RoutingRequest:
    return RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=make_text_request(),
    )


def make_candidate(
    route_number: int = 1,
    priority: int = 10,
) -> RoutingCandidate:
    return RoutingCandidate(
        route_id=UUID(int=route_number),
        provider_id=UUID(int=100),
        model_id=UUID(int=1000 + route_number),
        provider_slug="test-provider",
        external_id=f"test-model-{route_number}",
        priority=priority,
        catalog_revision=1,
    )


def make_estimate() -> TokenEstimate:
    return TokenEstimate(
        input_tokens=100,
        output_tokens=128,
    )


def make_eligible_assessment(
    route_number: int = 1,
) -> CandidateAssessment:
    return CandidateAssessment(
        candidate=make_candidate(route_number),
        estimate=make_estimate(),
    )


def make_rejected_assessment(
    route_number: int = 1,
) -> CandidateAssessment:
    return CandidateAssessment(
        candidate=make_candidate(route_number),
        rejection_reasons=(RoutingRejectionReason.MODEL_DISABLED,),
    )


def attempt_attribute_assignment(
    instance: object,
    attribute: str,
    value: object,
) -> None:
    setattr(instance, attribute, value)


def test_routing_request_defaults_to_text() -> None:
    request = make_routing_request()

    assert request.purpose == RoutePurpose.CONVERSATION
    assert request.required_capabilities == frozenset({ModelCapability.TEXT})


def test_routing_request_preserves_generation_request() -> None:
    text_request = make_text_request()

    request = RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=text_request,
    )

    assert request.request is text_request


def test_routing_request_accepts_additional_capabilities() -> None:
    capabilities = frozenset(
        {
            ModelCapability.TEXT,
            ModelCapability.TOOL_CALLING,
        }
    )

    request = RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=make_text_request(),
        required_capabilities=capabilities,
    )

    assert request.required_capabilities == capabilities


def test_routing_request_rejects_empty_capabilities() -> None:
    with pytest.raises(
        RoutingContractError,
        match="requires the TEXT capability",
    ):
        replace(
            make_routing_request(),
            required_capabilities=frozenset(),
        )


def test_routing_request_requires_text_capability() -> None:
    with pytest.raises(
        RoutingContractError,
        match="requires the TEXT capability",
    ):
        replace(
            make_routing_request(),
            required_capabilities=frozenset({ModelCapability.VISION}),
        )


def test_routing_request_rejects_invalid_capability_values() -> None:
    capabilities = cast(
        frozenset[ModelCapability],
        frozenset({"text"}),
    )

    with pytest.raises(
        RoutingContractError,
        match="ModelCapability values",
    ):
        replace(
            make_routing_request(),
            required_capabilities=capabilities,
        )


def test_routing_request_rejects_mutable_capabilities() -> None:
    capabilities = cast(
        frozenset[ModelCapability],
        {ModelCapability.TEXT},
    )

    with pytest.raises(
        RoutingContractError,
        match="must be a frozenset",
    ):
        replace(
            make_routing_request(),
            required_capabilities=capabilities,
        )


def test_routing_request_rejects_invalid_purpose() -> None:
    purpose = cast(RoutePurpose, "conversation")

    with pytest.raises(
        RoutingContractError,
        match="purpose must be a RoutePurpose",
    ):
        replace(
            make_routing_request(),
            purpose=purpose,
        )


def test_routing_request_rejects_invalid_generation_request() -> None:
    invalid_request = cast(TextGenerationRequest, None)

    with pytest.raises(
        RoutingContractError,
        match="must be a TextGenerationRequest",
    ):
        replace(
            make_routing_request(),
            request=invalid_request,
        )


def test_candidate_preserves_identity() -> None:
    candidate = make_candidate()

    assert candidate.route_id == UUID(int=1)
    assert candidate.provider_id == UUID(int=100)
    assert candidate.model_id == UUID(int=1001)
    assert candidate.provider_slug == "test-provider"
    assert candidate.external_id == "test-model-1"
    assert candidate.priority == 10
    assert candidate.catalog_revision == 1


def test_candidate_is_immutable() -> None:
    candidate = make_candidate()

    with pytest.raises(FrozenInstanceError):
        attempt_attribute_assignment(
            candidate,
            "priority",
            20,
        )


def test_candidate_accepts_zero_priority() -> None:
    candidate = make_candidate(priority=0)

    assert candidate.priority == 0


@pytest.mark.parametrize("priority", [-1, -100, True, False])
def test_candidate_rejects_invalid_priority(
    priority: int,
) -> None:
    with pytest.raises(
        RoutingContractError,
        match="priority must be a nonnegative integer",
    ):
        make_candidate(priority=priority)


def test_candidate_rejects_noninteger_priority() -> None:
    priority = cast(int, "10")

    with pytest.raises(
        RoutingContractError,
        match="priority must be a nonnegative integer",
    ):
        make_candidate(priority=priority)


def test_candidate_accepts_zero_catalog_revision() -> None:
    candidate = replace(
        make_candidate(),
        catalog_revision=0,
    )

    assert candidate.catalog_revision == 0


@pytest.mark.parametrize("revision", [-1, -100, True, False])
def test_candidate_rejects_invalid_catalog_revision(
    revision: int,
) -> None:
    with pytest.raises(
        RoutingContractError,
        match="catalog_revision must be a nonnegative integer",
    ):
        replace(
            make_candidate(),
            catalog_revision=revision,
        )


def test_candidate_rejects_noninteger_catalog_revision() -> None:
    revision = cast(int, 1.5)

    with pytest.raises(
        RoutingContractError,
        match="catalog_revision must be a nonnegative integer",
    ):
        replace(
            make_candidate(),
            catalog_revision=revision,
        )


def test_candidate_rejects_nil_route_identifier() -> None:
    with pytest.raises(
        RoutingContractError,
        match="route_id must be a non-nil UUID",
    ):
        replace(
            make_candidate(),
            route_id=UUID(int=0),
        )


def test_candidate_rejects_invalid_route_identifier_type() -> None:
    route_id = cast(UUID, "invalid-route")

    with pytest.raises(
        RoutingContractError,
        match="route_id must be a non-nil UUID",
    ):
        replace(
            make_candidate(),
            route_id=route_id,
        )


def test_candidate_rejects_nil_provider_identifier() -> None:
    with pytest.raises(
        RoutingContractError,
        match="provider_id must be a non-nil UUID",
    ):
        replace(
            make_candidate(),
            provider_id=UUID(int=0),
        )


def test_candidate_rejects_nil_model_identifier() -> None:
    with pytest.raises(
        RoutingContractError,
        match="model_id must be a non-nil UUID",
    ):
        replace(
            make_candidate(),
            model_id=UUID(int=0),
        )


@pytest.mark.parametrize(
    "provider_slug",
    ["", " ", " test-provider", "test-provider ", "x" * 65],
)
def test_candidate_rejects_invalid_provider_slug(
    provider_slug: str,
) -> None:
    with pytest.raises(
        RoutingContractError,
        match="provider_slug",
    ):
        replace(
            make_candidate(),
            provider_slug=provider_slug,
        )


def test_candidate_rejects_nonstring_provider_slug() -> None:
    provider_slug = cast(str, None)

    with pytest.raises(
        RoutingContractError,
        match="provider_slug",
    ):
        replace(
            make_candidate(),
            provider_slug=provider_slug,
        )


@pytest.mark.parametrize(
    "external_id",
    ["", " ", " model", "model ", "x" * 256],
)
def test_candidate_rejects_invalid_external_id(
    external_id: str,
) -> None:
    with pytest.raises(
        RoutingContractError,
        match="external_id",
    ):
        replace(
            make_candidate(),
            external_id=external_id,
        )


def test_candidate_rejects_nonstring_external_id() -> None:
    external_id = cast(str, 123)

    with pytest.raises(
        RoutingContractError,
        match="external_id",
    ):
        replace(
            make_candidate(),
            external_id=external_id,
        )


def test_candidate_accepts_provider_specific_external_id() -> None:
    candidate = replace(
        make_candidate(),
        external_id="models/example-text-model",
    )

    assert candidate.external_id == "models/example-text-model"


def test_eligible_assessment_requires_estimate() -> None:
    with pytest.raises(
        RoutingContractError,
        match="require a token estimate",
    ):
        CandidateAssessment(
            candidate=make_candidate(),
        )


def test_eligible_assessment_preserves_estimate() -> None:
    assessment = make_eligible_assessment()

    assert assessment.eligible is True
    assert assessment.rejection_reasons == ()
    assert assessment.estimate == make_estimate()


def test_rejected_assessment_does_not_require_estimate() -> None:
    assessment = make_rejected_assessment()

    assert assessment.eligible is False
    assert assessment.estimate is None


def test_rejected_assessment_can_preserve_estimate() -> None:
    assessment = CandidateAssessment(
        candidate=make_candidate(),
        estimate=make_estimate(),
        rejection_reasons=(RoutingRejectionReason.QUOTA_EXCEEDED,),
    )

    assert assessment.eligible is False
    assert assessment.estimate == make_estimate()


def test_assessment_preserves_multiple_rejection_reasons() -> None:
    reasons = (
        RoutingRejectionReason.PROVIDER_DISABLED,
        RoutingRejectionReason.MODEL_DISABLED,
        RoutingRejectionReason.ECONOMIC_POLICY_DENIED,
    )

    assessment = CandidateAssessment(
        candidate=make_candidate(),
        rejection_reasons=reasons,
    )

    assert assessment.eligible is False
    assert assessment.rejection_reasons == reasons


def test_assessment_rejects_duplicate_reasons() -> None:
    reason = RoutingRejectionReason.MODEL_DISABLED

    with pytest.raises(
        RoutingContractError,
        match="rejection reasons must be unique",
    ):
        CandidateAssessment(
            candidate=make_candidate(),
            rejection_reasons=(reason, reason),
        )


def test_assessment_rejects_invalid_reason_values() -> None:
    reasons = cast(
        tuple[RoutingRejectionReason, ...],
        ("invalid_reason",),
    )

    with pytest.raises(
        RoutingContractError,
        match="Invalid candidate rejection reason",
    ):
        CandidateAssessment(
            candidate=make_candidate(),
            rejection_reasons=reasons,
        )


def test_assessment_rejects_mutable_reasons() -> None:
    reasons = cast(
        tuple[RoutingRejectionReason, ...],
        [RoutingRejectionReason.MODEL_DISABLED],
    )

    with pytest.raises(
        RoutingContractError,
        match="must be a tuple",
    ):
        CandidateAssessment(
            candidate=make_candidate(),
            rejection_reasons=reasons,
        )


def test_assessment_rejects_invalid_estimate() -> None:
    invalid_estimate = cast(TokenEstimate, 128)

    with pytest.raises(
        RoutingContractError,
        match="estimate must be a TokenEstimate",
    ):
        CandidateAssessment(
            candidate=make_candidate(),
            estimate=invalid_estimate,
        )


def test_assessment_rejects_invalid_candidate() -> None:
    invalid_candidate = cast(RoutingCandidate, None)

    with pytest.raises(
        RoutingContractError,
        match="candidate must be a RoutingCandidate",
    ):
        CandidateAssessment(
            candidate=invalid_candidate,
            estimate=make_estimate(),
        )


def test_decision_accepts_empty_candidate_collection() -> None:
    decision = RoutingDecision(
        evaluated_at=datetime.now(UTC),
        assessments=(),
    )

    assert decision.has_selection is False
    assert decision.selected_assessment is None
    assert decision.eligible_assessments == ()
    assert decision.rejected_assessments == ()


def test_decision_accepts_only_rejected_candidates() -> None:
    assessment = make_rejected_assessment()

    decision = RoutingDecision(
        evaluated_at=datetime.now(UTC),
        assessments=(assessment,),
    )

    assert decision.has_selection is False
    assert decision.eligible_assessments == ()
    assert decision.rejected_assessments == (assessment,)


def test_decision_accepts_eligible_selection() -> None:
    assessment = make_eligible_assessment()

    decision = RoutingDecision(
        evaluated_at=datetime.now(UTC),
        assessments=(assessment,),
        selected_route_id=assessment.candidate.route_id,
    )

    assert decision.has_selection is True
    assert decision.selected_assessment == assessment


def test_decision_preserves_eligible_and_rejected_candidates() -> None:
    first = make_eligible_assessment(1)
    second = make_rejected_assessment(2)
    third = make_eligible_assessment(3)

    decision = RoutingDecision(
        evaluated_at=datetime.now(UTC),
        assessments=(first, second, third),
        selected_route_id=third.candidate.route_id,
    )

    assert decision.selected_assessment == third
    assert decision.eligible_assessments == (first, third)
    assert decision.rejected_assessments == (second,)


def test_decision_rejects_missing_selection_when_eligible() -> None:
    with pytest.raises(
        RoutingContractError,
        match="Eligible candidates require a selection",
    ):
        RoutingDecision(
            evaluated_at=datetime.now(UTC),
            assessments=(make_eligible_assessment(),),
        )


def test_decision_rejects_unknown_selected_route() -> None:
    with pytest.raises(
        RoutingContractError,
        match="Selected route must exist",
    ):
        RoutingDecision(
            evaluated_at=datetime.now(UTC),
            assessments=(make_eligible_assessment(),),
            selected_route_id=UUID(int=9999),
        )


def test_decision_rejects_nil_selected_route() -> None:
    with pytest.raises(
        RoutingContractError,
        match="selected_route_id must be a non-nil UUID",
    ):
        RoutingDecision(
            evaluated_at=datetime.now(UTC),
            assessments=(make_eligible_assessment(),),
            selected_route_id=UUID(int=0),
        )


def test_decision_rejects_selection_without_candidates() -> None:
    with pytest.raises(
        RoutingContractError,
        match="Selected route must exist",
    ):
        RoutingDecision(
            evaluated_at=datetime.now(UTC),
            assessments=(),
            selected_route_id=UUID(int=1),
        )


def test_decision_rejects_ineligible_selection() -> None:
    assessment = make_rejected_assessment()

    with pytest.raises(
        RoutingContractError,
        match="Selected route must be eligible",
    ):
        RoutingDecision(
            evaluated_at=datetime.now(UTC),
            assessments=(assessment,),
            selected_route_id=assessment.candidate.route_id,
        )


def test_decision_rejects_duplicate_routes() -> None:
    assessment = make_eligible_assessment()

    with pytest.raises(
        RoutingContractError,
        match="route identifiers must be unique",
    ):
        RoutingDecision(
            evaluated_at=datetime.now(UTC),
            assessments=(assessment, assessment),
            selected_route_id=assessment.candidate.route_id,
        )


def test_decision_rejects_naive_timestamp() -> None:
    timestamp = datetime(2026, 12, 16, 12, 0)

    with pytest.raises(
        RoutingContractError,
        match="timezone-aware datetime",
    ):
        RoutingDecision(
            evaluated_at=timestamp,
            assessments=(),
        )


def test_decision_rejects_invalid_timestamp_type() -> None:
    timestamp = cast(datetime, "2026-12-16")

    with pytest.raises(
        RoutingContractError,
        match="timezone-aware datetime",
    ):
        RoutingDecision(
            evaluated_at=timestamp,
            assessments=(),
        )


def test_decision_rejects_mutable_assessments() -> None:
    assessments = cast(
        tuple[CandidateAssessment, ...],
        [],
    )

    with pytest.raises(
        RoutingContractError,
        match="assessments must be a tuple",
    ):
        RoutingDecision(
            evaluated_at=datetime.now(UTC),
            assessments=assessments,
        )


def test_decision_rejects_invalid_assessments() -> None:
    assessments = cast(
        tuple[CandidateAssessment, ...],
        (None,),
    )

    with pytest.raises(
        RoutingContractError,
        match="Invalid candidate assessment",
    ):
        RoutingDecision(
            evaluated_at=datetime.now(UTC),
            assessments=assessments,
        )


def test_rejection_reasons_have_unique_values() -> None:
    values = [reason.value for reason in RoutingRejectionReason.__members__.values()]

    assert len(values) == len(set(values))


def test_rejection_reasons_are_machine_readable() -> None:
    assert RoutingRejectionReason.QUOTA_EXCEEDED.value == "quota_exceeded"

    assert RoutingRejectionReason.ECONOMIC_POLICY_DENIED.value == "economic_policy_denied"
