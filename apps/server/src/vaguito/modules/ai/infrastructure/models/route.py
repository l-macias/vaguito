from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from vaguito.infrastructure.database.base import Base
from vaguito.infrastructure.database.mixins import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class AIRoute(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    __tablename__ = "ai_routes"

    __table_args__ = (
        UniqueConstraint(
            "purpose",
            "priority",
            name="uq_ai_routes_purpose_priority",
        ),
        UniqueConstraint(
            "purpose",
            "model_id",
            name="uq_ai_routes_purpose_model_id",
        ),
        CheckConstraint(
            "priority >= 0",
            name="priority_non_negative",
        ),
    )

    purpose: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    model_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("ai_models.id"),
        nullable=False,
        index=True,
    )

    priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )
