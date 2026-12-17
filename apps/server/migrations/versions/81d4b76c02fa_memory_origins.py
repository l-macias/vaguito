"""Record approval provenance without copying user text."""

import sqlalchemy as sa
from alembic import op

revision = "81d4b76c02fa"
down_revision = "5b91ce703af2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "memory_origins",
        sa.Column("version", sa.Uuid(), primary_key=True),
        sa.Column("source_turn", sa.Uuid(), sa.ForeignKey("conversation_turns.id"), nullable=False),
        sa.Column("review_turn", sa.Uuid(), sa.ForeignKey("conversation_turns.id"), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("memory_origins")
