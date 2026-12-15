from datetime import UTC
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.administration import AuditAction
from vaguito.modules.ai.domain.capabilities import (
    CapabilityEvidence,
    CapabilitySnapshot,
    EvidenceDecision,
    EvidenceKind,
)
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.exceptions import (
    CatalogIntegrityError,
    CatalogNotFoundError,
)
from vaguito.modules.ai.infrastructure.mappers import (
    model_to_domain,
    normalize_datetime,
    normalize_optional_datetime,
)
from vaguito.modules.ai.infrastructure.models import (
    AIModel,
    AIProvider,
)
from vaguito.modules.ai.infrastructure.models.audit import AICatalogAudit
from vaguito.modules.ai.infrastructure.models.capability_evidence import (
    AICapabilityEvidence,
)


def evidence_to_domain(
    record: AICapabilityEvidence,
) -> CapabilityEvidence:
    return CapabilityEvidence(
        id=record.id,
        model_id=record.model_id,
        revision=record.revision,
        decision=EvidenceDecision(
            capability=ModelCapability(record.capability),
            kind=EvidenceKind(record.kind),
            reference=record.reference,
            recorded_at=normalize_datetime(
                record.recorded_at,
            ),
            observed_at=normalize_optional_datetime(
                record.observed_at,
            ),
            expires_at=normalize_optional_datetime(
                record.expires_at,
            ),
        ),
    )


def resolve_audit_action(kind: EvidenceKind) -> AuditAction:
    match kind:
        case EvidenceKind.OPERATOR_ATTESTATION:
            return AuditAction.CAPABILITY_ATTESTED

        case EvidenceKind.TECHNICAL_PROBE:
            return AuditAction.CAPABILITY_VERIFIED

        case EvidenceKind.REVOCATION:
            return AuditAction.CAPABILITY_REVOKED


class SQLAlchemyCapabilityRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def _claim_provider(
        self,
        session: AsyncSession,
        provider_slug: str,
    ) -> AIProvider:
        statement = (
            update(AIProvider)
            .where(
                AIProvider.slug == provider_slug,
            )
            .values(
                catalog_revision=AIProvider.catalog_revision + 1,
                updated_at=AIProvider.updated_at,
            )
            .returning(AIProvider)
        )

        result = await session.execute(statement)
        provider = result.scalar_one_or_none()

        if provider is None:
            raise CatalogNotFoundError("Provider was not found.")

        return provider

    async def _get_model(
        self,
        session: AsyncSession,
        provider_slug: str,
        external_id: str,
    ) -> AIModel:
        statement = (
            select(AIModel)
            .join(
                AIProvider,
                AIProvider.id == AIModel.provider_id,
            )
            .where(
                AIProvider.slug == provider_slug,
                AIModel.external_id == external_id,
            )
        )

        result = await session.execute(statement)
        model = result.scalar_one_or_none()

        if model is None:
            raise CatalogNotFoundError("Model was not found for the selected provider.")

        return model

    def _record_audit(
        self,
        session: AsyncSession,
        provider_id: UUID,
        evidence: CapabilityEvidence,
    ) -> None:
        decision = evidence.decision

        session.add(
            AICatalogAudit(
                provider_id=provider_id,
                model_id=evidence.model_id,
                action=resolve_audit_action(
                    decision.kind,
                ).value,
                revision=evidence.revision,
                details={
                    "evidence_id": str(evidence.id),
                    "capability": decision.capability.value,
                    "kind": decision.kind.value,
                },
            )
        )

    async def append(
        self,
        provider_slug: str,
        external_id: str,
        decision: EvidenceDecision,
    ) -> CapabilityEvidence:
        try:
            async with self._database.session() as session:
                async with session.begin():
                    provider = await self._claim_provider(
                        session,
                        provider_slug,
                    )

                    model = await self._get_model(
                        session,
                        provider_slug,
                        external_id,
                    )

                    record = AICapabilityEvidence(
                        model_id=model.id,
                        revision=provider.catalog_revision,
                        capability=decision.capability.value,
                        kind=decision.kind.value,
                        reference=decision.reference,
                        recorded_at=decision.recorded_at.astimezone(UTC),
                        observed_at=(
                            decision.observed_at.astimezone(UTC)
                            if decision.observed_at is not None
                            else None
                        ),
                        expires_at=(
                            decision.expires_at.astimezone(UTC)
                            if decision.expires_at is not None
                            else None
                        ),
                    )

                    session.add(record)

                    await session.flush()

                    evidence = evidence_to_domain(record)

                    self._record_audit(
                        session,
                        provider.id,
                        evidence,
                    )

                return evidence

        except IntegrityError:
            raise CatalogIntegrityError(
                "Capability evidence violated an integrity constraint."
            ) from None

    async def get_snapshot(
        self,
        provider_slug: str,
        external_id: str,
    ) -> CapabilitySnapshot:
        async with self._database.session() as session:
            model = await self._get_model(
                session,
                provider_slug,
                external_id,
            )

            latest_revisions = (
                select(
                    func.max(AICapabilityEvidence.revision),
                )
                .where(
                    AICapabilityEvidence.model_id == model.id,
                )
                .group_by(
                    AICapabilityEvidence.capability,
                )
            )

            statement = select(
                AICapabilityEvidence,
            ).where(
                AICapabilityEvidence.model_id == model.id,
                AICapabilityEvidence.revision.in_(
                    latest_revisions,
                ),
            )

            records = await session.scalars(statement)

            return CapabilitySnapshot(
                model=model_to_domain(model),
                evidence=tuple(evidence_to_domain(record) for record in records),
            )

    async def list_history(
        self,
        provider_slug: str,
        external_id: str,
        limit: int,
    ) -> list[CapabilityEvidence]:
        async with self._database.session() as session:
            model = await self._get_model(
                session,
                provider_slug,
                external_id,
            )

            statement = (
                select(AICapabilityEvidence)
                .where(
                    AICapabilityEvidence.model_id == model.id,
                )
                .order_by(
                    AICapabilityEvidence.revision.desc(),
                )
                .limit(limit)
            )

            records = await session.scalars(statement)

            return [evidence_to_domain(record) for record in records]
