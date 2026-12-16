from datetime import UTC
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from vaguito.modules.ai.domain.capabilities import (
    CapabilityEvidence,
    EvidenceDecision,
    EvidenceKind,
)
from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    ExecutionMode,
    ReservationStatus,
)
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.exceptions import CatalogIntegrityError
from vaguito.modules.ai.domain.inference import ExecutionTarget
from vaguito.modules.ai.domain.technical_probe import (
    TechnicalEvidenceConflict,
)
from vaguito.modules.ai.infrastructure.mappers import (
    model_to_domain,
    normalize_datetime,
)
from vaguito.modules.ai.infrastructure.models.capability_evidence import (
    AICapabilityEvidence,
)
from vaguito.modules.ai.infrastructure.models.economics import (
    AIUsageReservation,
)
from vaguito.modules.ai.infrastructure.models.provider import AIProvider
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    SQLAlchemyCapabilityRepository,
    evidence_to_domain,
)


class SQLAlchemyTechnicalEvidenceRepository(
    SQLAlchemyCapabilityRepository,
):
    async def record_verified_text(
        self,
        *,
        target: ExecutionTarget,
        reservation_id: UUID,
        decision: EvidenceDecision,
    ) -> CapabilityEvidence:
        expected_reference = f"text-probe:v1;reservation={reservation_id};challenge=exact-match"

        if (
            decision.capability != ModelCapability.TEXT
            or decision.kind != EvidenceKind.TECHNICAL_PROBE
            or decision.reference != expected_reference
        ):
            raise TechnicalEvidenceConflict("Invalid technical evidence decision.")

        observed_at = decision.observed_at
        expires_at = decision.expires_at

        if observed_at is None or expires_at is None:
            raise TechnicalEvidenceConflict(
                "Technical evidence requires observation and expiration dates."
            )

        try:
            async with self._database.session() as session:
                async with session.begin():
                    if session.get_bind().dialect.name != "sqlite":
                        raise TechnicalEvidenceConflict(
                            "Technical evidence requires SQLite authorization."
                        )

                    statement = (
                        update(AIProvider)
                        .where(
                            AIProvider.id == target.provider.id,
                            AIProvider.slug == target.provider.slug,
                            AIProvider.catalog_revision == target.catalog_revision,
                        )
                        .values(
                            catalog_revision=AIProvider.catalog_revision + 1,
                            updated_at=AIProvider.updated_at,
                        )
                        .returning(AIProvider)
                    )

                    result = await session.execute(
                        statement,
                    )

                    provider = result.scalar_one_or_none()

                    if provider is None:
                        raise TechnicalEvidenceConflict(
                            "Catalog revision changed during the technical probe."
                        )

                    model = await self._get_model(
                        session,
                        target.provider.slug,
                        target.model.external_id,
                    )

                    if model_to_domain(model) != target.model:
                        raise TechnicalEvidenceConflict("Model changed during the technical probe.")

                    reservation = await session.get(
                        AIUsageReservation,
                        reservation_id,
                    )

                    if reservation is None:
                        raise TechnicalEvidenceConflict(
                            "Technical probe reservation was not found."
                        )

                    actual_tokens = reservation.actual_tokens
                    finalized_at = reservation.finalized_at

                    if (
                        reservation.model_id != model.id
                        or reservation.mode != ExecutionMode.PROBE.value
                        or reservation.operation != EconomicOperation.GENERATE_CONTENT.value
                        or reservation.status != ReservationStatus.FINALIZED.value
                        or actual_tokens is None
                        or actual_tokens <= 0
                        or actual_tokens > reservation.reserved_tokens
                        or reservation.accounted_tokens < actual_tokens
                        or reservation.dispatched_at is None
                        or finalized_at is None
                    ):
                        raise TechnicalEvidenceConflict(
                            "Reservation does not authorize technical evidence."
                        )

                    if normalize_datetime(finalized_at) > observed_at:
                        raise TechnicalEvidenceConflict(
                            "Observation precedes reservation finalization."
                        )

                    duplicate_statement = select(
                        AICapabilityEvidence.id,
                    ).where(
                        AICapabilityEvidence.model_id == model.id,
                        AICapabilityEvidence.reference == expected_reference,
                    )

                    duplicate = await session.scalar(
                        duplicate_statement.limit(1),
                    )

                    if duplicate is not None:
                        raise TechnicalEvidenceConflict("Technical probe evidence already exists.")

                    record = AICapabilityEvidence(
                        model_id=model.id,
                        revision=provider.catalog_revision,
                        capability=decision.capability.value,
                        kind=decision.kind.value,
                        reference=decision.reference,
                        recorded_at=decision.recorded_at.astimezone(UTC),
                        observed_at=observed_at.astimezone(UTC),
                        expires_at=expires_at.astimezone(UTC),
                    )

                    session.add(record)

                    await session.flush()

                    evidence = evidence_to_domain(
                        record,
                    )

                    self._record_audit(
                        session,
                        provider.id,
                        evidence,
                    )

                return evidence

        except IntegrityError:
            raise CatalogIntegrityError(
                "Technical evidence violated an integrity constraint."
            ) from None
