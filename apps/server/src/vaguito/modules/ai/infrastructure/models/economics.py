from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from vaguito.infrastructure.database.base import Base
from vaguito.infrastructure.database.mixins import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class AIEconomicLock(Base):
    __tablename__ = "ai_economic_lock"

    __table_args__ = (
        CheckConstraint(
            "id = 1",
            name="singleton",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=False,
    )

    revision: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

    last_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class AIQuotaGroup(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ai_quota_groups"

    __table_args__ = (
        UniqueConstraint(
            "provider_id",
            "slug",
            name="uq_ai_quota_groups_provider_slug",
        ),
        CheckConstraint(
            "rpm > 0 AND tpm > 0 AND rpd > 0",
            name="positive_limits",
        ),
    )

    provider_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("ai_providers.id"),
        nullable=False,
    )

    slug: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    rpm: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    tpm: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    rpd: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    blocked: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )

    revision: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )


class AIEconomicPolicy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ai_economic_policies"

    __table_args__ = (
        UniqueConstraint(
            "model_id",
            "operation",
            name="uq_ai_economic_policies_model_operation",
        ),
        CheckConstraint(
            "classification IN ('free_confirmed', 'unknown', 'paid', 'revoked')",
            name="valid_classification",
        ),
        CheckConstraint(
            "classification = 'free_confirmed' OR (NOT allow_inference AND NOT allow_probe)",
            name="free_authorization",
        ),
    )

    model_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("ai_models.id"),
        nullable=False,
    )

    group_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("ai_quota_groups.id"),
        nullable=False,
    )

    operation: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    reference: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    allow_inference: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
    )

    allow_probe: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
    )

    revision: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )


class AIUsageReservation(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "ai_usage_reservations"

    __table_args__ = (
        Index(
            "ix_ai_usage_reservations_group_accounted",
            "group_id",
            "accounted_at",
        ),
        CheckConstraint(
            "reserved_tokens > 0 AND accounted_tokens >= reserved_tokens",
            name="positive_reservation",
        ),
        CheckConstraint(
            "actual_tokens IS NULL OR actual_tokens >= 0",
            name="valid_actual_tokens",
        ),
        CheckConstraint(
            "status IN ('reserved', 'dispatched', 'finalized', 'cancelled')",
            name="valid_status",
        ),
    )

    model_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("ai_models.id"),
        nullable=False,
    )

    group_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("ai_quota_groups.id"),
        nullable=False,
    )

    policy_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("ai_economic_policies.id"),
        nullable=False,
    )

    policy_revision: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    group_revision: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    mode: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    operation: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    reserved_tokens: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    accounted_tokens: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    actual_tokens: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    accounted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    dispatched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    finalized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
