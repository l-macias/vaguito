import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[4]

ALEMBIC_CONFIG = PROJECT_ROOT / "alembic.ini"

CATALOG_TABLES = {
    "ai_providers",
    "ai_models",
    "ai_routes",
}


def run_alembic(*arguments: str) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            str(ALEMBIC_CONFIG),
            *arguments,
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert result.returncode == 0, (
        f"Alembic command failed: {arguments}\n{result.stdout}\n{result.stderr}"
    )


def get_tables(database_path: Path) -> set[str]:
    with closing(sqlite3.connect(database_path)) as connection:
        rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()

        return {str(row[0]) for row in rows}


def test_upgrade_creates_catalog_tables(
    tmp_path: Path,
) -> None:
    run_alembic("upgrade", "head")

    tables = get_tables(tmp_path / "test.db")

    assert CATALOG_TABLES.issubset(tables)
    assert "alembic_version" in tables


def test_downgrade_removes_catalog_tables(
    tmp_path: Path,
) -> None:
    run_alembic("upgrade", "head")
    run_alembic("downgrade", "base")

    tables = get_tables(tmp_path / "test.db")

    assert CATALOG_TABLES.isdisjoint(tables)


def test_schema_can_be_rebuilt(
    tmp_path: Path,
) -> None:
    run_alembic("upgrade", "head")
    run_alembic("downgrade", "base")
    run_alembic("upgrade", "head")

    tables = get_tables(tmp_path / "test.db")

    assert CATALOG_TABLES.issubset(tables)


def test_schema_matches_orm_metadata() -> None:
    run_alembic("upgrade", "head")
    run_alembic("check")
