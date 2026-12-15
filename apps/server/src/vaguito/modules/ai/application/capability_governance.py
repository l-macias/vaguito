from collections.abc import Callable
from datetime import datetime

from vaguito.modules.ai.application.catalog_sync import utc_now
from vaguito.modules.ai.domain.capabilities import (
    CapabilityEvidence,
    CapabilityReport,
    CapabilityRepository,
    EvidenceDecision,
    EvidenceKind,
    build_capability_report,
)
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.validation import validate_text


class CapabilityGovernanceService:
    def __init__(
        self,
        repository: CapabilityRepository,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._repository = repository
        self._clock = clock

    def _validate_identity(
        self,
        provider_slug: str,
        external_id: str,
    ) -> None:
        validate_text(
            provider_slug,
            "provider_slug",
            64,
        )

        validate_text(
            external_id,
            "external_id",
            255,
        )

    async def attest(
        self,
        *,
        provider_slug: str,
        external_id: str,
        capability: ModelCapability,
        reference: str,
        observed_at: datetime,
        expires_at: datetime,
    ) -> CapabilityEvidence:
        self._validate_identity(
            provider_slug,
            external_id,
        )

        decision = EvidenceDecision(
            capability=capability,
            kind=EvidenceKind.OPERATOR_ATTESTATION,
            reference=reference,
            recorded_at=self._clock(),
            observed_at=observed_at,
            expires_at=expires_at,
        )

        return await self._repository.append(
            provider_slug,
            external_id,
            decision,
        )

    async def revoke(
        self,
        *,
        provider_slug: str,
        external_id: str,
        capability: ModelCapability,
        reference: str,
    ) -> CapabilityEvidence:
        self._validate_identity(
            provider_slug,
            external_id,
        )

        decision = EvidenceDecision(
            capability=capability,
            kind=EvidenceKind.REVOCATION,
            reference=reference,
            recorded_at=self._clock(),
        )

        return await self._repository.append(
            provider_slug,
            external_id,
            decision,
        )

    async def report(
        self,
        provider_slug: str,
        external_id: str,
    ) -> CapabilityReport:
        self._validate_identity(
            provider_slug,
            external_id,
        )

        snapshot = await self._repository.get_snapshot(
            provider_slug,
            external_id,
        )

        return build_capability_report(
            snapshot,
            self._clock(),
        )

    async def history(
        self,
        provider_slug: str,
        external_id: str,
        limit: int,
    ) -> list[CapabilityEvidence]:
        self._validate_identity(
            provider_slug,
            external_id,
        )

        if not 1 <= limit <= 1000:
            raise DomainValidationError("History limit must be between 1 and 1000.")

        return await self._repository.list_history(
            provider_slug,
            external_id,
            limit,
        )
