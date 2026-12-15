from sqlalchemy import JSON, Boolean, Integer, String, false, text
from sqlalchemy.orm import Mapped, mapped_column

from vaguito.infrastructure.database.base import Base
from vaguito.infrastructure.database.mixins import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class AIProvider(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    Base,
):
    __tablename__ = "ai_providers"

    slug: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
    )

    display_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    adapter: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    credential_ref: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )

    enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )

    settings: Mapped[dict[str, object]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )

    catalog_revision: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )
