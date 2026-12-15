from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from vaguito.infrastructure.database.base import Base
from vaguito.infrastructure.database.mixins import UUIDPrimaryKeyMixin


class AICapabilityEvidence(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "ai_capability_evidence"

    __table_args__ = (
        UniqueConstraint(
            "model_id",
            "revision",
            name="uq_ai_capability_evidence_model_revision",
        ),
        Index(
            "ix_ai_capability_evidence_model_cap_revision",
            "model_id",
            "capability",
            "revision",
        ),
        CheckConstraint(
            "revision > 0",
            name="revision_positive",
        ),
        CheckConstraint(
            "kind IN ('operator_attestation', 'technical_probe', 'revocation')",
            name="valid_kind",
        ),
        CheckConstraint(
            "(kind = 'revocation' "
            "AND observed_at IS NULL AND expires_at IS NULL) "
            "OR (kind <> 'revocation' "
            "AND observed_at IS NOT NULL AND expires_at IS NOT NULL)",
            name="valid_event_shape",
        ),
    )

    model_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("ai_models.id"),
        nullable=False,
    )

    revision: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    capability: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    kind: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    reference: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    observed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
