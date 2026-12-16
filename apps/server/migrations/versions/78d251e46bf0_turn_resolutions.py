"""Record explicit administrative closure without storing message content."""

import sqlalchemy as sa
from alembic import op

revision = "78d251e46bf0"
down_revision = "2f8c6d4e91a3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "conversation_turn_resolutions",
        sa.Column("turn_id", sa.Uuid(), sa.ForeignKey("conversation_turns.id"), primary_key=True),
        sa.Column("evidence", sa.String(32), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "evidence IN ('absent','cancelled','finalized_known','finalized_unknown')",
            name="terminal_evidence",
        ),
    )


def downgrade() -> None:
    op.drop_table("conversation_turn_resolutions")
