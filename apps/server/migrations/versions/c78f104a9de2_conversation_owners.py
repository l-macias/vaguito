"""Bind new private histories to their membership and originating session."""

import sqlalchemy as sa
from alembic import op

revision = "c78f104a9de2"
down_revision = "b649e1af308d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE conversations SET revision=revision WHERE 0")
    op.create_table(
        "conversation_owners",
        sa.Column(
            "conversation_id", sa.Uuid(), sa.ForeignKey("conversations.id"), primary_key=True
        ),
        sa.Column(
            "membership_id", sa.Uuid(), sa.ForeignKey("household_memberships.id"), nullable=False
        ),
        sa.Column("session_id", sa.Uuid(), nullable=False),
    )


def downgrade() -> None:
    op.execute("UPDATE conversation_owners SET session_id=session_id WHERE 0")
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT 1 FROM conversation_owners)")):
        raise RuntimeError("Downgrade blocked: private histories exist.")
    op.drop_table("conversation_owners")
