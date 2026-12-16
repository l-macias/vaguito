from collections.abc import Callable
from datetime import UTC, datetime

from vaguito.modules.ai.application.execution_registry import ExecutionRegistry
from vaguito.modules.ai.application.execution_validation import (
    ModelInputLimitExceeded,
    ModelOutputLimitExceeded,
    prepare_text_execution,
    validate_execution_estimate,
)
from vaguito.modules.ai.domain.capabilities import (
    CapabilitySnapshot,
    CapabilityStatus,
    build_capability_report,
)
from vaguito.modules.ai.domain.economics import EconomicOperation
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.execution_errors import ExecutionConfigurationError
from vaguito.modules.ai.domain.inference import TokenEstimate, TokenEstimator
from vaguito.modules.ai.domain.provider_errors import ProviderError
from vaguito.modules.ai.domain.routing import (
    RoutingCandidate,
    RoutingContractError,
    RoutingRejectionReason,
    RoutingRequest,
)
from vaguito.modules.ai.domain.technical_eligibility import (
    RoutingSnapshot,
    RoutingSnapshotReader,
    TechnicalAssessment,
)
from vaguito.modules.ai.domain.token_estimation import (
    EstimationProfileNotFound,
    RequestLimitExceeded,
)

# The current catalog uses Gemini's generateContent spelling. Also accept the
# provider-independent operation name. Other aliases require explicit support.
_TEXT_OPERATIONS = frozenset({"generateContent", EconomicOperation.GENERATE_CONTENT.value})


def utc_now() -> datetime:
    return datetime.now(UTC)


def _matches_candidate(
    request: RoutingRequest,
    candidate: RoutingCandidate,
    snapshot: RoutingSnapshot,
) -> bool:
    route = snapshot.route
    target = snapshot.target
    return (
        route.id == candidate.route_id
        and route.purpose == request.purpose.value
        and route.model_id == candidate.model_id
        and route.priority == candidate.priority
        and target.provider.id == candidate.provider_id
        and target.provider.slug == candidate.provider_slug
        and target.model.id == candidate.model_id
        and target.model.external_id == candidate.external_id
        and target.catalog_revision == candidate.catalog_revision
    )


def _capability_rejection(status: CapabilityStatus) -> RoutingRejectionReason | None:
    match status:
        case CapabilityStatus.VERIFIED:
            return None
        case CapabilityStatus.EXPIRED:
            return RoutingRejectionReason.CAPABILITY_EXPIRED
        case CapabilityStatus.REVOKED:
            return RoutingRejectionReason.CAPABILITY_REVOKED
        case _:
            return RoutingRejectionReason.CAPABILITY_UNVERIFIED


class TechnicalEligibilityService:
    """Evaluate candidates using local snapshots, without execution or quota reservations."""

    def __init__(
        self,
        *,
        snapshots: RoutingSnapshotReader,
        registry: ExecutionRegistry,
        estimator: TokenEstimator,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._snapshots = snapshots
        self._registry = registry
        self._estimator = estimator
        self._clock = clock

    async def assess(
        self,
        request: RoutingRequest,
        candidate: RoutingCandidate,
    ) -> TechnicalAssessment:
        assessments = await self.assess_many(request, (candidate,))
        return assessments[0]

    async def assess_many(
        self,
        request: RoutingRequest,
        candidates: tuple[RoutingCandidate, ...],
    ) -> tuple[TechnicalAssessment, ...]:
        if not candidates:
            return ()
        if len({candidate.route_id for candidate in candidates}) != len(candidates):
            raise RoutingContractError("Duplicate candidate route identifiers.")

        snapshots = await self._snapshots.load_many(candidates)
        evaluated_at = self._clock()
        if evaluated_at.tzinfo is None or evaluated_at.utcoffset() is None:
            raise RoutingContractError("Technical evaluation requires a timezone-aware clock.")

        return tuple(
            self._assess_snapshot(
                request, candidate, snapshots.get(candidate.route_id), evaluated_at
            )
            for candidate in candidates
        )

    def _assess_snapshot(
        self,
        request: RoutingRequest,
        candidate: RoutingCandidate,
        snapshot: RoutingSnapshot | None,
        evaluated_at: datetime,
    ) -> TechnicalAssessment:
        if snapshot is None or not _matches_candidate(request, candidate, snapshot):
            return TechnicalAssessment(
                candidate=candidate,
                rejection_reasons=(RoutingRejectionReason.CATALOG_CHANGED,),
            )

        target = snapshot.target
        reasons: list[RoutingRejectionReason] = []

        if not snapshot.route.enabled:
            reasons.append(RoutingRejectionReason.ROUTE_DISABLED)
        if not target.provider.enabled:
            reasons.append(RoutingRejectionReason.PROVIDER_DISABLED)
        if not target.model.enabled:
            reasons.append(RoutingRejectionReason.MODEL_DISABLED)
        if not target.model.available:
            reasons.append(RoutingRejectionReason.MODEL_UNAVAILABLE)

        report = build_capability_report(
            CapabilitySnapshot(model=target.model, evidence=snapshot.evidence),
            evaluated_at,
        )
        for assessment in report.capabilities:
            if assessment.capability in request.required_capabilities:
                reason = _capability_rejection(assessment.status)
                if reason is not None:
                    reasons.append(reason)

        if _TEXT_OPERATIONS.isdisjoint(target.model.supported_operations):
            reasons.append(RoutingRejectionReason.OPERATION_UNSUPPORTED)

        if not self._registry.contains_text(target.provider.adapter):
            reasons.append(RoutingRejectionReason.ADAPTER_UNAVAILABLE)
        elif not self._registry.has_text_preflight(target.provider.adapter):
            reasons.append(RoutingRejectionReason.PREFLIGHT_UNAVAILABLE)

        # Do not resolve credentials or estimate requests for already rejected candidates.
        if reasons:
            return TechnicalAssessment(
                candidate=candidate,
                rejection_reasons=tuple(dict.fromkeys(reasons)),
            )

        estimate: TokenEstimate | None = None
        try:
            estimate = self._estimator.estimate(target, request.request)
            validate_execution_estimate(target, request.request, estimate)
        except EstimationProfileNotFound:
            reasons.append(RoutingRejectionReason.ESTIMATION_PROFILE_UNAVAILABLE)
        except RequestLimitExceeded:
            reasons.append(RoutingRejectionReason.REQUEST_LIMIT_EXCEEDED)
        except ModelInputLimitExceeded:
            reasons.append(RoutingRejectionReason.MODEL_INPUT_LIMIT_EXCEEDED)
        except ModelOutputLimitExceeded:
            reasons.append(RoutingRejectionReason.MODEL_OUTPUT_LIMIT_EXCEEDED)
        except (ExecutionConfigurationError, DomainValidationError):
            reasons.append(RoutingRejectionReason.EXECUTION_CONFIGURATION_INVALID)

        if not reasons:
            try:
                # Only local preflight. Never invoke the returned execution callback.
                prepare_text_execution(self._registry, target, request.request)
            except (ExecutionConfigurationError, ProviderError):
                reasons.append(RoutingRejectionReason.EXECUTION_CONFIGURATION_INVALID)

        return TechnicalAssessment(
            candidate=candidate,
            rejection_reasons=tuple(reasons),
            estimate=estimate,
        )
