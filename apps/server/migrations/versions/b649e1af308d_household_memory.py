"""Separate legacy, shared and personal keys without assigning historical data."""

import sqlalchemy as sa
from alembic import op

revision = "b649e1af308d"
down_revision = "81d4b76c02fa"
branch_labels = None
depends_on = None


def _lock() -> None:
    # Force a SQLite write transaction before DDL, including the downgrade guard.
    op.execute("UPDATE memory_entries SET key = key WHERE 0")


def upgrade() -> None:
    _lock()
    for table in ("households", "people"):
        op.create_table(table, sa.Column("id", sa.Uuid(), primary_key=True))
    op.create_table(
        "household_memberships",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("household_id", sa.Uuid(), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("person_id", sa.Uuid(), sa.ForeignKey("people.id"), nullable=False),
        sa.Column("active", sa.Boolean(create_constraint=True, name="active_flag"), nullable=False),
        sa.UniqueConstraint("household_id", "person_id"),
    )
    with op.batch_alter_table("memory_entries", recreate="always") as batch:
        batch.drop_constraint("pk_memory_entries", type_="primary")
        batch.drop_constraint("uq_memory_entries_version", type_="unique")
        batch.create_primary_key("pk_memory_entries", ["version"])
        batch.add_column(sa.Column("household_id", sa.Uuid()))
        batch.add_column(sa.Column("owner_id", sa.Uuid()))
        batch.create_foreign_key(
            "fk_memory_entries_household_id_households", "households", ["household_id"], ["id"]
        )
        batch.create_foreign_key(
            "fk_memory_entries_household_id_household_memberships",
            "household_memberships",
            ["household_id", "owner_id"],
            ["household_id", "person_id"],
        )
        batch.create_check_constraint("owner_home", "owner_id IS NULL OR household_id IS NOT NULL")
    for name, columns, condition in (
        ("legacy", ["key"], "household_id IS NULL"),
        ("shared", ["household_id", "key"], "household_id IS NOT NULL AND owner_id IS NULL"),
        ("personal", ["household_id", "owner_id", "key"], "owner_id IS NOT NULL"),
    ):
        op.create_index(
            "uq_memory_" + name,
            "memory_entries",
            columns,
            unique=True,
            sqlite_where=sa.text(condition),
        )


def downgrade() -> None:
    _lock()
    occupied = op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS(SELECT 1 FROM households) OR EXISTS(SELECT 1 FROM people) "
            "OR EXISTS(SELECT 1 FROM household_memberships) "
            "OR EXISTS(SELECT 1 FROM memory_entries WHERE "
            "household_id IS NOT NULL OR owner_id IS NOT NULL)"
        )
    )
    if occupied:
        raise RuntimeError("Downgrade blocked: household data exists.")
    for name in ("legacy", "shared", "personal"):
        op.drop_index("uq_memory_" + name, table_name="memory_entries")
    with op.batch_alter_table("memory_entries", recreate="always") as batch:
        batch.drop_constraint("pk_memory_entries", type_="primary")
        batch.create_primary_key("pk_memory_entries", ["key"])
        batch.create_unique_constraint("uq_memory_entries_version", ["version"])
        batch.drop_constraint(op.f("ck_memory_entries_owner_home"), type_="check")
        batch.drop_constraint("fk_memory_entries_household_id_households", type_="foreignkey")
        batch.drop_constraint(
            "fk_memory_entries_household_id_household_memberships", type_="foreignkey"
        )
        batch.drop_column("owner_id")
        batch.drop_column("household_id")
    for table in ("household_memberships", "people", "households"):
        op.drop_table(table)
