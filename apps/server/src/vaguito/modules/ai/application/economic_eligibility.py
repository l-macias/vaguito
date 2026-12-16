from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from uuid import UUID

from vaguito.modules.ai.domain.economic_eligibility import EconomicSnapshot, RoutingEconomicReader
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    EconomicPolicyDenied,
    ExecutionMode,
    QuotaExceeded,
    ensure_policy_allows,
    ensure_quota_available,
)
from vaguito.modules.ai.domain.routing import (
    CandidateAssessment,
    RoutingContractError,
    RoutingRejectionReason,
    RoutingRequest,
)
from vaguito.modules.ai.domain.technical_eligibility import TechnicalAssessment


def utc_now() -> datetime:
    return datetime.now(UTC)


def evaluate_economics(
    request: RoutingRequest,
    technical: TechnicalAssessment,
    snapshot: EconomicSnapshot | None,
    now: datetime,
) -> CandidateAssessment:
    candidate = technical.candidate
    estimate = technical.estimate
    reasons: list[RoutingRejectionReason] = list(technical.rejection_reasons)
    if not technical.technically_eligible:
        return CandidateAssessment(
            candidate=candidate, rejection_reasons=tuple(reasons), estimate=estimate
        )
    if estimate is None:
        raise RoutingContractError("Technical assessment requires an estimate.")
    if (
        snapshot is None
        or snapshot.candidate != candidate
        or snapshot.purpose != request.purpose.value
    ):
        reasons.append(RoutingRejectionReason.CATALOG_CHANGED)
    else:
        if not snapshot.route_enabled:
            reasons.append(RoutingRejectionReason.ROUTE_DISABLED)
        if not snapshot.provider_enabled:
            reasons.append(RoutingRejectionReason.PROVIDER_DISABLED)
        if not snapshot.model_enabled:
            reasons.append(RoutingRejectionReason.MODEL_DISABLED)
        if not snapshot.model_available:
            reasons.append(RoutingRejectionReason.MODEL_UNAVAILABLE)
        if not snapshot.coordination_available or (
            snapshot.last_economic_at is not None and now < snapshot.last_economic_at
        ):
            reasons.append(RoutingRejectionReason.ECONOMIC_POLICY_DENIED)
        policy = snapshot.policy
        group = snapshot.group
        if policy is None:
            reasons.append(RoutingRejectionReason.ECONOMIC_POLICY_MISSING)
        elif (
            group is None
            or group.provider_id != candidate.provider_id
            or policy.model_id != candidate.model_id
            or policy.group_id != group.id
            or policy.operation != EconomicOperation.GENERATE_CONTENT
        ):
            reasons.append(RoutingRejectionReason.ECONOMIC_POLICY_DENIED)
        else:
            try:
                ensure_policy_allows(policy.decision, ExecutionMode.INFERENCE, now)
            except EconomicPolicyDenied:
                if (
                    policy.decision.classification == EconomicClassification.FREE_CONFIRMED
                    and policy.decision.expires_at <= now
                ):
                    reasons.append(RoutingRejectionReason.ECONOMIC_POLICY_EXPIRED)
                else:
                    reasons.append(RoutingRejectionReason.ECONOMIC_POLICY_DENIED)
            if group.blocked or snapshot.stale_dispatch:
                reasons.append(RoutingRejectionReason.QUOTA_GROUP_BLOCKED)
            try:
                ensure_quota_available(group.limits, snapshot.consumption, estimate.total_tokens)
            except QuotaExceeded:
                reasons.append(RoutingRejectionReason.QUOTA_EXCEEDED)
    return CandidateAssessment(
        candidate=candidate, rejection_reasons=tuple(dict.fromkeys(reasons)), estimate=estimate
    )


class EconomicEligibilityService:
    def __init__(
        self, *, reader: RoutingEconomicReader, clock: Callable[[], datetime] = utc_now
    ) -> None:
        self._reader = reader
        self._clock = clock

    async def assess_many(
        self, request: RoutingRequest, technical: tuple[TechnicalAssessment, ...]
    ) -> tuple[CandidateAssessment, ...]:
        if len({item.candidate.route_id for item in technical}) != len(technical):
            raise RoutingContractError("Duplicate candidate route identifiers.")
        candidates = tuple(item.candidate for item in technical if item.technically_eligible)
        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise RoutingContractError("Economic evaluation requires a timezone-aware clock.")
        now = now.astimezone(UTC)
        snapshots: Mapping[UUID, EconomicSnapshot] = (
            await self._reader.load_many(candidates, now) if candidates else {}
        )
        return tuple(
            evaluate_economics(request, item, snapshots.get(item.candidate.route_id), now)
            for item in technical
        )
