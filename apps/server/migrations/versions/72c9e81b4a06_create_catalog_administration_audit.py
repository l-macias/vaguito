"""Create catalog administration audit.

Revision ID: 72c9e81b4a06
Revises: 4bd827a63f19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "72c9e81b4a06"
down_revision: str | None = "4bd827a63f19"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_catalog_audit",
        sa.Column(
            "provider_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "model_id",
            sa.Uuid(),
            nullable=True,
        ),
        sa.Column(
            "action",
            sa.String(64),
            nullable=False,
        ),
        sa.Column(
            "revision",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "details",
            sa.JSON(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_ai_catalog_audit"),
        ),
        sa.ForeignKeyConstraint(
            ["provider_id"],
            ["ai_providers.id"],
            name=op.f("fk_ai_catalog_audit_provider_id_ai_providers"),
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["ai_models.id"],
            name=op.f("fk_ai_catalog_audit_model_id_ai_models"),
        ),
    )

    op.create_index(
        "ix_ai_catalog_audit_provider_id",
        "ai_catalog_audit",
        ["provider_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ai_catalog_audit_provider_id",
        table_name="ai_catalog_audit",
    )

    op.drop_table("ai_catalog_audit")
