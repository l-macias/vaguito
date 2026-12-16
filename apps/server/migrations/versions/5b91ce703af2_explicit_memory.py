"""Explicit local memory, independent of the conversation log."""

import sqlalchemy as sa
from alembic import op

revision = "5b91ce703af2"
down_revision = "78d251e46bf0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "memory_entries",
        sa.Column("key", sa.String(48), primary_key=True),
        sa.Column("version", sa.Uuid(), nullable=False, unique=True),
        sa.Column("value", sa.String(512), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(key) BETWEEN 1 AND 48", name="key_length"),
        sa.CheckConstraint("length(CAST(value AS BLOB)) BETWEEN 1 AND 512", name="value_length"),
    )


def downgrade() -> None:
    op.drop_table("memory_entries")
