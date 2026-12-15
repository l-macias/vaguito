from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from vaguito.infrastructure.database.base import Base
from vaguito.infrastructure.database.mixins import (
    UUIDPrimaryKeyMixin,
)


class AICatalogAudit(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "ai_catalog_audit"

    provider_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("ai_providers.id"),
        nullable=False,
        index=True,
    )

    model_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("ai_models.id"),
        nullable=True,
    )

    action: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    revision: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    details: Mapped[dict[str, object]] = mapped_column(
        JSON,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
