from datetime import datetime
from uuid import UUID

from vaguito.modules.ai.application.schemas import CatalogOutput
from vaguito.modules.ai.domain.capabilities import (
    CapabilityStatus,
    EvidenceKind,
)
from vaguito.modules.ai.domain.enums import ModelCapability


class EvidenceDecisionOutput(CatalogOutput):
    capability: ModelCapability
    kind: EvidenceKind
    reference: str
    recorded_at: datetime
    observed_at: datetime | None
    expires_at: datetime | None


class CapabilityEvidenceOutput(CatalogOutput):
    id: UUID
    model_id: UUID
    revision: int
    decision: EvidenceDecisionOutput


class CapabilityAssessmentOutput(CatalogOutput):
    capability: ModelCapability
    status: CapabilityStatus
    latest_evidence: CapabilityEvidenceOutput | None


class CapabilityReportOutput(CatalogOutput):
    model_id: UUID
    external_id: str
    evaluated_at: datetime
    catalog_hints: tuple[str, ...]
    supported_operations: tuple[str, ...]
    capabilities: tuple[CapabilityAssessmentOutput, ...]
