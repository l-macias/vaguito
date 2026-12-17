"""Local terminal credentials, rotating sessions and minimal access records."""

import sqlalchemy as sa
from alembic import op

revision = "d71f39c284ae"
down_revision = "c78f104a9de2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE households SET id=id WHERE 0")
    op.create_table(
        "household_terminals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("household_id", sa.Uuid(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("channel", sa.String(8), nullable=False),
        sa.Column("verifier", sa.LargeBinary(32), nullable=False),
        sa.Column(
            "revoked", sa.Boolean(create_constraint=True, name="revoked_flag"), nullable=False
        ),
        sa.CheckConstraint("channel IN ('private','shared')", name="channel"),
        sa.CheckConstraint("length(verifier) = 32", name="verifier"),
    )
    op.create_table(
        "household_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "terminal_id", sa.Uuid(), sa.ForeignKey("household_terminals.id"), nullable=False
        ),
        sa.Column("membership_id", sa.Uuid(), sa.ForeignKey("household_memberships.id")),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verifier", sa.LargeBinary(32), nullable=False),
        sa.Column(
            "revoked", sa.Boolean(create_constraint=True, name="revoked_flag"), nullable=False
        ),
        sa.CheckConstraint("expires_at > issued_at", name="interval"),
        sa.CheckConstraint("length(verifier) = 32", name="verifier"),
    )
    op.create_index(
        "uq_household_current_session",
        "household_sessions",
        ["terminal_id"],
        unique=True,
        sqlite_where=sa.text("revoked = 0"),
    )
    op.create_table(
        "household_admissions",
        sa.Column("digest", sa.LargeBinary(32), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_household_admissions_expires_at", "household_admissions", ["expires_at"])
    op.create_table(
        "household_denials",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("correlation", sa.LargeBinary(32), nullable=False),
        sa.Column("stage", sa.String(16), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("stage IN ('authentication','replay','permission')", name="stage"),
    )


def downgrade() -> None:
    op.execute("UPDATE household_terminals SET id=id WHERE 0")
    tables = (
        "household_denials",
        "household_admissions",
        "household_sessions",
        "household_terminals",
    )
    for table in tables:
        if op.get_bind().scalar(sa.text(f"SELECT EXISTS(SELECT 1 FROM {table})")):
            raise RuntimeError("Downgrade blocked: local authentication data exists.")
    for table in tables:
        op.drop_table(table)
