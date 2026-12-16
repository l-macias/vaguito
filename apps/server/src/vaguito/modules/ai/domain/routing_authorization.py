from dataclasses import dataclass

from vaguito.modules.ai.domain.enums import ModelCapability, RoutePurpose
from vaguito.modules.ai.domain.execution_errors import ExecutionAuthorizationError
from vaguito.modules.ai.domain.inference import ExecutionTarget, TokenEstimate
from vaguito.modules.ai.domain.routing import CandidateAssessment, RoutingCandidate, RoutingRequest


@dataclass(frozen=True, slots=True, kw_only=True)
class RoutingAuthorization:
    """Internal selection binding, not a grant of execution authority."""

    candidate: RoutingCandidate
    purpose: RoutePurpose
    required_capabilities: frozenset[ModelCapability]
    estimate: TokenEstimate

    @classmethod
    def from_assessment(
        cls, request: RoutingRequest, assessment: CandidateAssessment
    ) -> "RoutingAuthorization":
        if not assessment.eligible or assessment.estimate is None:
            raise ExecutionAuthorizationError("Routing candidate is not eligible.")
        return cls(
            candidate=assessment.candidate,
            purpose=request.purpose,
            required_capabilities=request.required_capabilities,
            estimate=assessment.estimate,
        )

    def __post_init__(self) -> None:
        if ModelCapability.TEXT not in self.required_capabilities:
            raise ExecutionAuthorizationError("Routing requires verified text capability.")

    def validate_target(self, target: ExecutionTarget) -> None:
        candidate = self.candidate
        if (
            candidate.provider_id != target.provider.id
            or candidate.model_id != target.model.id
            or candidate.provider_slug != target.provider.slug
            or candidate.external_id != target.model.external_id
            or candidate.catalog_revision != target.catalog_revision
        ):
            raise ExecutionAuthorizationError("Selected catalog target changed.")

    def validate_estimate(self, estimate: TokenEstimate) -> None:
        if self.estimate != estimate:
            raise ExecutionAuthorizationError("Selected token estimate changed.")
