"""Add conversation persistence.

Revision ID: 9a3c8d2e71b4
Revises: b64e9f1a207c
"""

import sqlalchemy as sa
from alembic import op

revision = "9a3c8d2e71b4"
down_revision = "b64e9f1a207c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("system_instruction", sa.Text(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("message_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
        sa.CheckConstraint(
            "status IN ('active', 'archived')", name=op.f("ck_conversations_valid_status")
        ),
        sa.CheckConstraint(
            "message_count >= 0 AND revision >= message_count",
            name=op.f("ck_conversations_valid_revision"),
        ),
        sa.CheckConstraint(
            "updated_at >= created_at", name=op.f("ck_conversations_valid_timestamps")
        ),
    )
    op.create_table(
        "conversation_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_messages")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_messages_conversation_id_conversations"),
        ),
        sa.UniqueConstraint(
            "conversation_id",
            "sequence",
            name=op.f("uq_conversation_messages_conversation_id_sequence"),
        ),
        sa.UniqueConstraint("execution_id", name=op.f("uq_conversation_messages_execution_id")),
        sa.CheckConstraint("sequence > 0", name=op.f("ck_conversation_messages_positive_sequence")),
        sa.CheckConstraint(
            "(role = 'user' AND execution_id IS NULL) OR "
            "(role = 'assistant' AND execution_id IS NOT NULL)",
            name=op.f("ck_conversation_messages_valid_role_execution"),
        ),
    )


def downgrade() -> None:
    op.drop_table("conversation_messages")
    op.drop_table("conversations")
