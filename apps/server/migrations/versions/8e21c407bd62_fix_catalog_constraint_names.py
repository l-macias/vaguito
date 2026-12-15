"""Fix catalog constraint names.

Revision ID: 8e21c407bd62
Revises: 6c135e57ef0f
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8e21c407bd62"
down_revision: str | None = "6c135e57ef0f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def rebuild_routes(
    priority_constraint: str,
    model_constraint: str,
) -> None:
    op.create_table(
        "ai_routes_migration",
        sa.Column("purpose", sa.String(64), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column(
            "enabled",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_ai_routes"),
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["ai_models.id"],
            name=op.f("fk_ai_routes_model_id_ai_models"),
        ),
        sa.CheckConstraint(
            "priority >= 0",
            name=op.f("ck_ai_routes_priority_non_negative"),
        ),
        sa.UniqueConstraint(
            "purpose",
            "priority",
            name=op.f(priority_constraint),
        ),
        sa.UniqueConstraint(
            "purpose",
            "model_id",
            name=op.f(model_constraint),
        ),
    )

    op.execute(
        """
        INSERT INTO ai_routes_migration (
            purpose,
            model_id,
            priority,
            enabled,
            id,
            created_at,
            updated_at
        )
        SELECT
            purpose,
            model_id,
            priority,
            enabled,
            id,
            created_at,
            updated_at
        FROM ai_routes
        """
    )

    op.drop_table("ai_routes")

    op.rename_table(
        "ai_routes_migration",
        "ai_routes",
    )

    op.create_index(
        "ix_ai_routes_model_id",
        "ai_routes",
        ["model_id"],
        unique=False,
    )


def upgrade() -> None:
    rebuild_routes(
        "uq_ai_routes_purpose_priority",
        "uq_ai_routes_purpose_model_id",
    )


def downgrade() -> None:
    rebuild_routes(
        "uq_ai_routes_purpose",
        "uq_ai_routes_purpose",
    )
