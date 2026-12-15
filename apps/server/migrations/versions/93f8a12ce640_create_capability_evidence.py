"""Create capability evidence.

Revision ID: 93f8a12ce640
Revises: 72c9e81b4a06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "93f8a12ce640"
down_revision: str | None = "72c9e81b4a06"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_capability_evidence",
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("capability", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("reference", sa.String(500), nullable=False),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "observed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_ai_capability_evidence"),
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["ai_models.id"],
            name=op.f("fk_ai_capability_evidence_model_id_ai_models"),
        ),
        sa.UniqueConstraint(
            "model_id",
            "revision",
            name=op.f("uq_ai_capability_evidence_model_revision"),
        ),
        sa.CheckConstraint(
            "revision > 0",
            name=op.f("ck_ai_capability_evidence_revision_positive"),
        ),
        sa.CheckConstraint(
            "kind IN ('operator_attestation', 'technical_probe', 'revocation')",
            name=op.f("ck_ai_capability_evidence_valid_kind"),
        ),
        sa.CheckConstraint(
            "(kind = 'revocation' "
            "AND observed_at IS NULL AND expires_at IS NULL) "
            "OR (kind <> 'revocation' "
            "AND observed_at IS NOT NULL AND expires_at IS NOT NULL)",
            name=op.f("ck_ai_capability_evidence_valid_event_shape"),
        ),
    )

    op.create_index(
        "ix_ai_capability_evidence_model_cap_revision",
        "ai_capability_evidence",
        ["model_id", "capability", "revision"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ai_capability_evidence_model_cap_revision",
        table_name="ai_capability_evidence",
    )

    op.drop_table("ai_capability_evidence")
