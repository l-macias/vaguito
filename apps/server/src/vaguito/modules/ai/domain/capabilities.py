from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from vaguito.modules.ai.domain.entities import Model
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.validation import (
    validate_aware_datetime,
    validate_text,
)


class EvidenceKind(StrEnum):
    OPERATOR_ATTESTATION = "operator_attestation"
    TECHNICAL_PROBE = "technical_probe"
    REVOCATION = "revocation"


class CapabilityStatus(StrEnum):
    UNVERIFIED = "unverified"
    ATTESTED = "attested"
    VERIFIED = "verified"
    EXPIRED = "expired"
    REVOKED = "revoked"


@dataclass(frozen=True, slots=True, kw_only=True)
class EvidenceDecision:
    capability: ModelCapability
    kind: EvidenceKind
    reference: str
    recorded_at: datetime
    observed_at: datetime | None = None
    expires_at: datetime | None = None

    def __post_init__(self) -> None:
        validate_text(
            self.reference,
            "reference",
            500,
        )

        validate_aware_datetime(
            self.recorded_at,
            "recorded_at",
        )

        validate_aware_datetime(
            self.observed_at,
            "observed_at",
        )

        validate_aware_datetime(
            self.expires_at,
            "expires_at",
        )

        if self.kind == EvidenceKind.REVOCATION:
            if self.observed_at is not None or self.expires_at is not None:
                raise DomainValidationError(
                    "Revocations cannot contain observation or expiration dates."
                )

            return

        if self.observed_at is None or self.expires_at is None:
            raise DomainValidationError("Evidence requires observation and expiration dates.")

        if self.observed_at > self.recorded_at:
            raise DomainValidationError("Observation cannot be in the future.")

        if self.expires_at <= self.recorded_at:
            raise DomainValidationError("New evidence must expire after its recording date.")


@dataclass(frozen=True, slots=True, kw_only=True)
class CapabilityEvidence:
    id: UUID
    model_id: UUID
    revision: int
    decision: EvidenceDecision

    def __post_init__(self) -> None:
        if self.revision <= 0:
            raise DomainValidationError("Evidence revision must be positive.")


@dataclass(frozen=True, slots=True, kw_only=True)
class CapabilitySnapshot:
    model: Model
    evidence: tuple[CapabilityEvidence, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class CapabilityAssessment:
    capability: ModelCapability
    status: CapabilityStatus
    latest_evidence: CapabilityEvidence | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class CapabilityReport:
    model_id: UUID
    external_id: str
    evaluated_at: datetime

    catalog_hints: tuple[str, ...]
    supported_operations: tuple[str, ...]

    capabilities: tuple[CapabilityAssessment, ...]


def evaluate_evidence(
    evidence: CapabilityEvidence | None,
    evaluated_at: datetime,
) -> CapabilityStatus:
    validate_aware_datetime(
        evaluated_at,
        "evaluated_at",
    )

    if evidence is None:
        return CapabilityStatus.UNVERIFIED

    decision = evidence.decision

    if decision.recorded_at > evaluated_at:
        return CapabilityStatus.UNVERIFIED

    if decision.kind == EvidenceKind.REVOCATION:
        return CapabilityStatus.REVOKED

    if decision.expires_at is None or decision.expires_at <= evaluated_at:
        return CapabilityStatus.EXPIRED

    if decision.kind == EvidenceKind.TECHNICAL_PROBE:
        return CapabilityStatus.VERIFIED

    if decision.kind == EvidenceKind.OPERATOR_ATTESTATION:
        return CapabilityStatus.ATTESTED

    return CapabilityStatus.UNVERIFIED


def build_capability_report(
    snapshot: CapabilitySnapshot,
    evaluated_at: datetime,
) -> CapabilityReport:
    validate_aware_datetime(
        evaluated_at,
        "evaluated_at",
    )

    latest: dict[
        ModelCapability,
        CapabilityEvidence,
    ] = {}

    for evidence in snapshot.evidence:
        if evidence.model_id != snapshot.model.id:
            raise DomainValidationError("Evidence does not belong to the model.")

        capability = evidence.decision.capability
        previous = latest.get(capability)

        if previous is None or evidence.revision > previous.revision:
            latest[capability] = evidence

    assessments = tuple(
        CapabilityAssessment(
            capability=capability,
            status=evaluate_evidence(
                latest.get(capability),
                evaluated_at,
            ),
            latest_evidence=latest.get(capability),
        )
        for capability in ModelCapability
    )

    return CapabilityReport(
        model_id=snapshot.model.id,
        external_id=snapshot.model.external_id,
        evaluated_at=evaluated_at.astimezone(UTC),
        catalog_hints=snapshot.model.capabilities,
        supported_operations=snapshot.model.supported_operations,
        capabilities=assessments,
    )


class CapabilityRepository(Protocol):
    async def append(
        self,
        provider_slug: str,
        external_id: str,
        decision: EvidenceDecision,
    ) -> CapabilityEvidence: ...

    async def get_snapshot(
        self,
        provider_slug: str,
        external_id: str,
    ) -> CapabilitySnapshot: ...

    async def list_history(
        self,
        provider_slug: str,
        external_id: str,
        limit: int,
    ) -> list[CapabilityEvidence]: ...
