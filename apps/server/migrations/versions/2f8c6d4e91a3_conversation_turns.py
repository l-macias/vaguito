"""Add durable conversation turns.

Revision ID: 2f8c6d4e91a3
Revises: 9a3c8d2e71b4
"""

import sqlalchemy as sa
from alembic import op

revision = "2f8c6d4e91a3"
down_revision = "9a3c8d2e71b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "conversation_turns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("user_message_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_message_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_turns")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_turns_conversation_id_conversations"),
        ),
        sa.ForeignKeyConstraint(
            ["user_message_id"],
            ["conversation_messages.id"],
            name=op.f("fk_conversation_turns_user_message_id_conversation_messages"),
        ),
        sa.ForeignKeyConstraint(
            ["assistant_message_id"],
            ["conversation_messages.id"],
            name=op.f("fk_conversation_turns_assistant_message_id_conversation_messages"),
        ),
        sa.UniqueConstraint("user_message_id", name=op.f("uq_conversation_turns_user_message_id")),
        sa.UniqueConstraint(
            "assistant_message_id", name=op.f("uq_conversation_turns_assistant_message_id")
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'completed', 'failed')",
            name=op.f("ck_conversation_turns_valid_status"),
        ),
        sa.CheckConstraint(
            "updated_at >= created_at", name=op.f("ck_conversation_turns_valid_timestamps")
        ),
        sa.CheckConstraint(
            "(status = 'completed' AND assistant_message_id IS NOT NULL "
            "AND assistant_message_id <> user_message_id) OR "
            "(status IN ('pending', 'failed') AND assistant_message_id IS NULL)",
            name=op.f("ck_conversation_turns_valid_completion"),
        ),
    )
    op.create_index(
        "ix_conversation_turns_pending",
        "conversation_turns",
        ["conversation_id"],
        unique=True,
        sqlite_where=sa.text("status = 'pending'"),
        postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_index("ix_conversation_turns_pending", table_name="conversation_turns")
    op.drop_table("conversation_turns")
