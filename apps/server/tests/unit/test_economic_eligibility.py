from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from vaguito.modules.ai.application.economic_eligibility import (
    EconomicEligibilityService,
    evaluate_economics,
)
from vaguito.modules.ai.domain.economic_eligibility import EconomicSnapshot
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    EconomicPolicy,
    PolicyDecision,
    QuotaConsumption,
    QuotaGroup,
    QuotaLimits,
)
from vaguito.modules.ai.domain.enums import RoutePurpose
from vaguito.modules.ai.domain.inference import (
    MessageRole,
    TextGenerationRequest,
    TextMessage,
    TokenEstimate,
)
from vaguito.modules.ai.domain.routing import (
    RoutingCandidate,
    RoutingContractError,
    RoutingRejectionReason,
    RoutingRequest,
)
from vaguito.modules.ai.domain.technical_eligibility import TechnicalAssessment

NOW = datetime(2026, 12, 16, tzinfo=UTC)


def request() -> RoutingRequest:
    return RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=TextGenerationRequest(
            messages=(TextMessage(role=MessageRole.USER, content="test"),), max_output_tokens=50
        ),
    )


def technical() -> TechnicalAssessment:
    return TechnicalAssessment(
        candidate=RoutingCandidate(
            route_id=UUID(int=1),
            provider_id=UUID(int=2),
            model_id=UUID(int=3),
            provider_slug="fake",
            external_id="text",
            priority=0,
            catalog_revision=7,
        ),
        estimate=TokenEstimate(input_tokens=50, output_tokens=50),
    )


def snapshot() -> EconomicSnapshot:
    candidate = technical().candidate
    group = QuotaGroup(
        id=UUID(int=4),
        provider_id=candidate.provider_id,
        slug="free",
        limits=QuotaLimits(rpm=2, tpm=200, rpd=3),
        blocked=False,
        revision=1,
    )
    policy = EconomicPolicy(
        id=UUID(int=5),
        model_id=candidate.model_id,
        group_id=group.id,
        operation=EconomicOperation.GENERATE_CONTENT,
        revision=2,
        decision=PolicyDecision(
            classification=EconomicClassification.FREE_CONFIRMED,
            reference="test",
            expires_at=NOW + timedelta(hours=1),
            allow_inference=True,
        ),
    )
    return EconomicSnapshot(
        candidate=candidate,
        route_enabled=True,
        purpose="conversation",
        provider_enabled=True,
        model_enabled=True,
        model_available=True,
        policy=policy,
        group=group,
        consumption=QuotaConsumption(minute_requests=1, minute_tokens=100, daily_requests=2),
        stale_dispatch=False,
        coordination_available=True,
        last_economic_at=NOW,
    )


def test_exact_quota_boundary_is_allowed() -> None:
    result = evaluate_economics(request(), technical(), snapshot(), NOW)
    assert result.eligible
    assert result.estimate == technical().estimate


@pytest.mark.parametrize(
    "consumption",
    [
        QuotaConsumption(minute_requests=2, minute_tokens=100, daily_requests=2),
        QuotaConsumption(minute_requests=1, minute_tokens=101, daily_requests=2),
        QuotaConsumption(minute_requests=1, minute_tokens=100, daily_requests=3),
    ],
)
def test_quota_exceeded(consumption: QuotaConsumption) -> None:
    result = evaluate_economics(
        request(), technical(), replace(snapshot(), consumption=consumption), NOW
    )
    assert result.rejection_reasons == (RoutingRejectionReason.QUOTA_EXCEEDED,)


@pytest.mark.parametrize(
    "classification",
    [EconomicClassification.PAID, EconomicClassification.UNKNOWN, EconomicClassification.REVOKED],
)
def test_nonfree_policy_denied(classification: EconomicClassification) -> None:
    state = snapshot()
    assert state.policy is not None
    policy = replace(
        state.policy,
        decision=replace(
            state.policy.decision, classification=classification, allow_inference=False
        ),
    )
    result = evaluate_economics(request(), technical(), replace(state, policy=policy), NOW)
    assert result.rejection_reasons == (RoutingRejectionReason.ECONOMIC_POLICY_DENIED,)


def test_expired_and_probe_only() -> None:
    state = snapshot()
    assert state.policy is not None
    expired = replace(state.policy, decision=replace(state.policy.decision, expires_at=NOW))
    probe = replace(
        state.policy,
        decision=replace(state.policy.decision, allow_inference=False, allow_probe=True),
    )
    assert evaluate_economics(
        request(), technical(), replace(state, policy=expired), NOW
    ).rejection_reasons == (RoutingRejectionReason.ECONOMIC_POLICY_EXPIRED,)
    assert evaluate_economics(
        request(), technical(), replace(state, policy=probe), NOW
    ).rejection_reasons == (RoutingRejectionReason.ECONOMIC_POLICY_DENIED,)


def test_group_blocked_and_stale_dispatch() -> None:
    state = snapshot()
    assert state.group is not None
    for blocked in (
        replace(state, group=replace(state.group, blocked=True)),
        replace(state, stale_dispatch=True),
    ):
        assert evaluate_economics(request(), technical(), blocked, NOW).rejection_reasons == (
            RoutingRejectionReason.QUOTA_GROUP_BLOCKED,
        )


def test_missing_policy_group_and_changed_catalog() -> None:
    state = snapshot()
    assert evaluate_economics(
        request(), technical(), replace(state, policy=None), NOW
    ).rejection_reasons == (RoutingRejectionReason.ECONOMIC_POLICY_MISSING,)
    assert evaluate_economics(
        request(), technical(), replace(state, group=None), NOW
    ).rejection_reasons == (RoutingRejectionReason.ECONOMIC_POLICY_DENIED,)
    assert evaluate_economics(request(), technical(), None, NOW).rejection_reasons == (
        RoutingRejectionReason.CATALOG_CHANGED,
    )
    changed = replace(state, candidate=replace(state.candidate, catalog_revision=8))
    assert evaluate_economics(request(), technical(), changed, NOW).rejection_reasons == (
        RoutingRejectionReason.CATALOG_CHANGED,
    )


def test_clock_and_coordination_fail_closed() -> None:
    state = snapshot()
    for invalid in (
        replace(state, coordination_available=False),
        replace(state, last_economic_at=NOW + timedelta(seconds=1)),
    ):
        assert evaluate_economics(request(), technical(), invalid, NOW).rejection_reasons == (
            RoutingRejectionReason.ECONOMIC_POLICY_DENIED,
        )


class Reader:
    def __init__(self) -> None:
        self.calls: list[tuple[RoutingCandidate, ...]] = []

    async def load_many(
        self, candidates: tuple[RoutingCandidate, ...], evaluated_at: datetime
    ) -> Mapping[UUID, EconomicSnapshot]:
        self.calls.append(candidates)
        assert evaluated_at == NOW
        return {snapshot().candidate.route_id: snapshot()}


async def test_technical_rejections_skip_economic_reads() -> None:
    reader = Reader()
    service = EconomicEligibilityService(reader=reader, clock=lambda: NOW)
    item = replace(technical(), rejection_reasons=(RoutingRejectionReason.MODEL_DISABLED,))
    result = await service.assess_many(request(), (item,))
    assert result[0].rejection_reasons == item.rejection_reasons
    assert not reader.calls


async def test_evaluation_preserves_order_and_rejects_duplicates() -> None:
    reader = Reader()
    service = EconomicEligibilityService(reader=reader, clock=lambda: NOW)
    item = technical()
    other = replace(
        item,
        candidate=replace(item.candidate, route_id=UUID(int=99)),
        rejection_reasons=(RoutingRejectionReason.MODEL_DISABLED,),
    )
    result = await service.assess_many(request(), (other, item))
    assert tuple(x.candidate for x in result) == (other.candidate, item.candidate)
    assert reader.calls == [(item.candidate,)]
    assert result[1].eligible
    with pytest.raises(RoutingContractError):
        await service.assess_many(request(), (item, item))
