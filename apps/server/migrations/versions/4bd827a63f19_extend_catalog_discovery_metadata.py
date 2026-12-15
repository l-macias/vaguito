"""Extend catalog discovery metadata.

Revision ID: 4bd827a63f19
Revises: 8e21c407bd62
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4bd827a63f19"
down_revision: str | None = "8e21c407bd62"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "ai_providers",
        sa.Column(
            "catalog_revision",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )

    op.add_column(
        "ai_models",
        sa.Column(
            "source",
            sa.String(16),
            server_default=sa.text("'manual'"),
            nullable=False,
        ),
    )

    op.add_column(
        "ai_models",
        sa.Column(
            "supported_operations",
            sa.JSON(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )

    op.add_column(
        "ai_models",
        sa.Column(
            "input_token_limit",
            sa.Integer(),
            nullable=True,
        ),
    )

    op.add_column(
        "ai_models",
        sa.Column(
            "output_token_limit",
            sa.Integer(),
            nullable=True,
        ),
    )

    op.add_column(
        "ai_models",
        sa.Column(
            "discovered_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "ai_models",
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.add_column(
        "ai_models",
        sa.Column(
            "last_verified_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("ai_models", "last_verified_at")
    op.drop_column("ai_models", "last_seen_at")
    op.drop_column("ai_models", "discovered_at")
    op.drop_column("ai_models", "output_token_limit")
    op.drop_column("ai_models", "input_token_limit")
    op.drop_column("ai_models", "supported_operations")
    op.drop_column("ai_models", "source")

    op.drop_column(
        "ai_providers",
        "catalog_revision",
    )
