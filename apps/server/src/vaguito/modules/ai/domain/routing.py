from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.enums import ModelCapability, RoutePurpose
from vaguito.modules.ai.domain.inference import (
    TextGenerationRequest,
    TokenEstimate,
)


class RoutingContractError(ValueError):
    """Raised when a routing domain contract is violated."""


class RoutingRejectionReason(StrEnum):
    """Stable, machine-readable candidate rejection reasons."""

    ROUTE_DISABLED = "route_disabled"
    PROVIDER_DISABLED = "provider_disabled"
    MODEL_DISABLED = "model_disabled"
    MODEL_UNAVAILABLE = "model_unavailable"

    CAPABILITY_UNVERIFIED = "capability_unverified"
    CAPABILITY_EXPIRED = "capability_expired"
    CAPABILITY_REVOKED = "capability_revoked"

    OPERATION_UNSUPPORTED = "operation_unsupported"
    ADAPTER_UNAVAILABLE = "adapter_unavailable"
    EXECUTION_PROFILE_UNAVAILABLE = "execution_profile_unavailable"
    EXECUTION_CONFIGURATION_INVALID = "execution_configuration_invalid"
    PREFLIGHT_UNAVAILABLE = "preflight_unavailable"
    ESTIMATION_PROFILE_UNAVAILABLE = "estimation_profile_unavailable"

    REQUEST_LIMIT_EXCEEDED = "request_limit_exceeded"
    MODEL_INPUT_LIMIT_EXCEEDED = "model_input_limit_exceeded"
    MODEL_OUTPUT_LIMIT_EXCEEDED = "model_output_limit_exceeded"

    ECONOMIC_POLICY_MISSING = "economic_policy_missing"
    ECONOMIC_POLICY_DENIED = "economic_policy_denied"
    ECONOMIC_POLICY_EXPIRED = "economic_policy_expired"

    QUOTA_GROUP_BLOCKED = "quota_group_blocked"
    QUOTA_EXCEEDED = "quota_exceeded"

    CATALOG_CHANGED = "catalog_changed"


def _require_instance(
    value: object,
    expected_type: type[object],
    error_message: str,
) -> None:
    """Validate runtime types at a domain boundary."""

    if not isinstance(value, expected_type):
        raise RoutingContractError(error_message)


def _validate_identifier(
    value: UUID,
    field_name: str,
) -> None:
    error_message = f"{field_name} must be a non-nil UUID."

    _require_instance(value, UUID, error_message)

    if value.int == 0:
        raise RoutingContractError(error_message)


def _validate_nonnegative_integer(
    value: int,
    field_name: str,
) -> None:
    error_message = f"{field_name} must be a nonnegative integer."

    _require_instance(value, int, error_message)

    if isinstance(value, bool) or value < 0:
        raise RoutingContractError(error_message)


def _validate_text_identifier(
    value: str,
    field_name: str,
    max_length: int,
) -> None:
    error_message = f"{field_name} must be a valid nonempty identifier."

    _require_instance(value, str, error_message)

    if not value or value != value.strip() or len(value) > max_length:
        raise RoutingContractError(error_message)


@dataclass(frozen=True, slots=True, kw_only=True)
class RoutingRequest:
    """A text execution request with explicit routing requirements."""

    purpose: RoutePurpose
    request: TextGenerationRequest
    required_capabilities: frozenset[ModelCapability] = frozenset({ModelCapability.TEXT})

    def __post_init__(self) -> None:
        _require_instance(
            self.purpose,
            RoutePurpose,
            "purpose must be a RoutePurpose.",
        )

        _require_instance(
            self.request,
            TextGenerationRequest,
            "request must be a TextGenerationRequest.",
        )

        _require_instance(
            self.required_capabilities,
            frozenset,
            "required_capabilities must be a frozenset.",
        )

        for capability in self.required_capabilities:
            _require_instance(
                capability,
                ModelCapability,
                "All required capabilities must be ModelCapability values.",
            )

        if ModelCapability.TEXT not in self.required_capabilities:
            raise RoutingContractError("Text routing requires the TEXT capability.")


@dataclass(frozen=True, slots=True, kw_only=True)
class RoutingCandidate:
    """A candidate identity obtained from a catalog route."""

    route_id: UUID
    provider_id: UUID
    model_id: UUID

    provider_slug: str
    external_id: str

    priority: int
    catalog_revision: int

    def __post_init__(self) -> None:
        _validate_identifier(self.route_id, "route_id")
        _validate_identifier(self.provider_id, "provider_id")
        _validate_identifier(self.model_id, "model_id")

        _validate_text_identifier(
            self.provider_slug,
            "provider_slug",
            64,
        )

        _validate_text_identifier(
            self.external_id,
            "external_id",
            255,
        )

        _validate_nonnegative_integer(
            self.priority,
            "priority",
        )

        _validate_nonnegative_integer(
            self.catalog_revision,
            "catalog_revision",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class CandidateAssessment:
    """Eligibility assessment for an individual candidate."""

    candidate: RoutingCandidate

    rejection_reasons: tuple[RoutingRejectionReason, ...] = ()
    estimate: TokenEstimate | None = None

    def __post_init__(self) -> None:
        _require_instance(
            self.candidate,
            RoutingCandidate,
            "candidate must be a RoutingCandidate.",
        )

        _require_instance(
            self.rejection_reasons,
            tuple,
            "rejection_reasons must be a tuple.",
        )

        for reason in self.rejection_reasons:
            _require_instance(
                reason,
                RoutingRejectionReason,
                "Invalid candidate rejection reason.",
            )

        if len(set(self.rejection_reasons)) != len(self.rejection_reasons):
            raise RoutingContractError("Candidate rejection reasons must be unique.")

        if self.estimate is not None:
            _require_instance(
                self.estimate,
                TokenEstimate,
                "estimate must be a TokenEstimate.",
            )

        if self.eligible and self.estimate is None:
            raise RoutingContractError("Eligible candidates require a token estimate.")

    @property
    def eligible(self) -> bool:
        return not self.rejection_reasons


@dataclass(frozen=True, slots=True, kw_only=True)
class RoutingDecision:
    """A selection result that does not authorize execution."""

    evaluated_at: datetime
    assessments: tuple[CandidateAssessment, ...]
    selected_route_id: UUID | None = None

    def __post_init__(self) -> None:
        error_message = "evaluated_at must be a timezone-aware datetime."

        _require_instance(
            self.evaluated_at,
            datetime,
            error_message,
        )

        if self.evaluated_at.tzinfo is None or self.evaluated_at.utcoffset() is None:
            raise RoutingContractError(error_message)

        _require_instance(
            self.assessments,
            tuple,
            "assessments must be a tuple.",
        )

        for assessment in self.assessments:
            _require_instance(
                assessment,
                CandidateAssessment,
                "Invalid candidate assessment.",
            )

        route_ids = {assessment.candidate.route_id for assessment in self.assessments}

        if len(route_ids) != len(self.assessments):
            raise RoutingContractError("Candidate route identifiers must be unique.")

        if self.selected_route_id is None:
            if self.eligible_assessments:
                raise RoutingContractError("Eligible candidates require a selection.")

            return

        _validate_identifier(
            self.selected_route_id,
            "selected_route_id",
        )

        selected = self.selected_assessment

        if selected is None:
            raise RoutingContractError("Selected route must exist in the assessments.")

        if not selected.eligible:
            raise RoutingContractError("Selected route must be eligible.")

    @property
    def selected_assessment(self) -> CandidateAssessment | None:
        return next(
            (
                assessment
                for assessment in self.assessments
                if assessment.candidate.route_id == self.selected_route_id
            ),
            None,
        )

    @property
    def eligible_assessments(
        self,
    ) -> tuple[CandidateAssessment, ...]:
        return tuple(assessment for assessment in self.assessments if assessment.eligible)

    @property
    def rejected_assessments(
        self,
    ) -> tuple[CandidateAssessment, ...]:
        return tuple(assessment for assessment in self.assessments if not assessment.eligible)

    @property
    def has_selection(self) -> bool:
        return self.selected_route_id is not None


class RoutingCandidateSource(Protocol):
    """Read-only discovery of configured routing candidates."""

    async def discover(
        self,
        request: RoutingRequest,
    ) -> tuple[RoutingCandidate, ...]: ...


class CandidateEligibilityEvaluator(Protocol):
    """Read-only technical and economic eligibility evaluation."""

    async def assess(
        self,
        request: RoutingRequest,
        candidate: RoutingCandidate,
    ) -> CandidateAssessment: ...


class ModelRouter(Protocol):
    """Selects a candidate without reserving or dispatching execution."""

    async def select(
        self,
        request: RoutingRequest,
    ) -> RoutingDecision: ...
