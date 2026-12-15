"""Create economic governance.

Revision ID: b64e9f1a207c
Revises: 93f8a12ce640
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b64e9f1a207c"
down_revision: str | None = "93f8a12ce640"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    lock = op.create_table(
        "ai_economic_lock",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column(
            "revision",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("last_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_ai_economic_lock"),
        ),
        sa.CheckConstraint(
            "id = 1",
            name=op.f("ck_ai_economic_lock_singleton"),
        ),
    )

    op.bulk_insert(
        lock,
        [{"id": 1, "revision": 0}],
    )

    op.create_table(
        "ai_quota_groups",
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("rpm", sa.Integer(), nullable=False),
        sa.Column("tpm", sa.Integer(), nullable=False),
        sa.Column("rpd", sa.Integer(), nullable=False),
        sa.Column(
            "blocked",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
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
            name=op.f("pk_ai_quota_groups"),
        ),
        sa.ForeignKeyConstraint(
            ["provider_id"],
            ["ai_providers.id"],
            name=op.f("fk_ai_quota_groups_provider_id_ai_providers"),
        ),
        sa.UniqueConstraint(
            "provider_id",
            "slug",
            name=op.f("uq_ai_quota_groups_provider_slug"),
        ),
        sa.CheckConstraint(
            "rpm > 0 AND tpm > 0 AND rpd > 0",
            name=op.f("ck_ai_quota_groups_positive_limits"),
        ),
    )

    op.create_table(
        "ai_economic_policies",
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("operation", sa.String(64), nullable=False),
        sa.Column("classification", sa.String(32), nullable=False),
        sa.Column("reference", sa.String(500), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("allow_inference", sa.Boolean(), nullable=False),
        sa.Column("allow_probe", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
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
            name=op.f("pk_ai_economic_policies"),
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["ai_models.id"],
            name=op.f("fk_ai_economic_policies_model_id_ai_models"),
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["ai_quota_groups.id"],
            name=op.f("fk_ai_economic_policies_group_id_ai_quota_groups"),
        ),
        sa.UniqueConstraint(
            "model_id",
            "operation",
            name=op.f("uq_ai_economic_policies_model_operation"),
        ),
        sa.CheckConstraint(
            "classification IN ('free_confirmed', 'unknown', 'paid', 'revoked')",
            name=op.f("ck_ai_economic_policies_valid_classification"),
        ),
        sa.CheckConstraint(
            "classification = 'free_confirmed' OR (NOT allow_inference AND NOT allow_probe)",
            name=op.f("ck_ai_economic_policies_free_authorization"),
        ),
    )

    op.create_table(
        "ai_usage_reservations",
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("policy_id", sa.Uuid(), nullable=False),
        sa.Column("policy_revision", sa.Integer(), nullable=False),
        sa.Column("group_revision", sa.Integer(), nullable=False),
        sa.Column("mode", sa.String(32), nullable=False),
        sa.Column("operation", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("reserved_tokens", sa.Integer(), nullable=False),
        sa.Column("accounted_tokens", sa.Integer(), nullable=False),
        sa.Column("actual_tokens", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accounted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_ai_usage_reservations"),
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["ai_models.id"],
            name=op.f("fk_ai_usage_reservations_model_id_ai_models"),
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["ai_quota_groups.id"],
            name=op.f("fk_ai_usage_reservations_group_id_ai_quota_groups"),
        ),
        sa.ForeignKeyConstraint(
            ["policy_id"],
            ["ai_economic_policies.id"],
            name=op.f("fk_ai_usage_reservations_policy_id_ai_economic_policies"),
        ),
        sa.CheckConstraint(
            "reserved_tokens > 0 AND accounted_tokens >= reserved_tokens",
            name=op.f("ck_ai_usage_reservations_positive_reservation"),
        ),
        sa.CheckConstraint(
            "actual_tokens IS NULL OR actual_tokens >= 0",
            name=op.f("ck_ai_usage_reservations_valid_actual_tokens"),
        ),
        sa.CheckConstraint(
            "status IN ('reserved', 'dispatched', 'finalized', 'cancelled')",
            name=op.f("ck_ai_usage_reservations_valid_status"),
        ),
    )

    op.create_index(
        "ix_ai_usage_reservations_group_accounted",
        "ai_usage_reservations",
        ["group_id", "accounted_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ai_usage_reservations_group_accounted",
        table_name="ai_usage_reservations",
    )

    op.drop_table("ai_usage_reservations")
    op.drop_table("ai_economic_policies")
    op.drop_table("ai_quota_groups")
    op.drop_table("ai_economic_lock")
