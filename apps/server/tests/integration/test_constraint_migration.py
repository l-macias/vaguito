import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_CONFIG = PROJECT_ROOT / "alembic.ini"

ORIGINAL_REVISION = "6c135e57ef0f"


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

    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"


def test_route_constraint_names_are_distinct(
    tmp_path: Path,
) -> None:
    run_alembic("upgrade", "head")

    with closing(sqlite3.connect(tmp_path / "test.db")) as connection:
        row = connection.execute(
            """
            SELECT sql
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'ai_routes'
            """
        ).fetchone()

        assert row is not None

        definition = str(row[0])

        assert "uq_ai_routes_purpose_priority" in definition
        assert "uq_ai_routes_purpose_model_id" in definition


def test_constraint_migration_preserves_data(
    tmp_path: Path,
) -> None:
    run_alembic("upgrade", ORIGINAL_REVISION)

    provider_id = uuid4().hex
    model_id = uuid4().hex
    route_id = uuid4().hex

    database_path = tmp_path / "test.db"

    with closing(sqlite3.connect(database_path)) as connection:
        connection.execute("PRAGMA foreign_keys=ON")

        connection.execute(
            """
            INSERT INTO ai_providers (
                id, slug, display_name, adapter, settings
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                provider_id,
                "test-provider",
                "Test Provider",
                "test",
                "{}",
            ),
        )

        connection.execute(
            """
            INSERT INTO ai_models (
                id, provider_id, external_id,
                display_name, capabilities
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                model_id,
                provider_id,
                "test-model",
                "Test Model",
                "[]",
            ),
        )

        connection.execute(
            """
            INSERT INTO ai_routes (
                id, purpose, model_id, priority, enabled
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                route_id,
                "conversation",
                model_id,
                0,
                1,
            ),
        )

        connection.commit()

        original = connection.execute(
            "SELECT * FROM ai_routes WHERE id = ?",
            (route_id,),
        ).fetchone()

    assert original is not None

    run_alembic("upgrade", "head")

    with closing(sqlite3.connect(database_path)) as connection:
        connection.execute("PRAGMA foreign_keys=ON")

        migrated = connection.execute(
            "SELECT * FROM ai_routes WHERE id = ?",
            (route_id,),
        ).fetchone()

        assert migrated == original

        violations = connection.execute("PRAGMA foreign_key_check").fetchall()

        assert violations == []

        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO ai_routes (
                    id, purpose, model_id, priority
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    uuid4().hex,
                    "conversation",
                    model_id,
                    1,
                ),
            )

        connection.rollback()

    run_alembic("downgrade", ORIGINAL_REVISION)

    with closing(sqlite3.connect(database_path)) as connection:
        restored = connection.execute(
            "SELECT * FROM ai_routes WHERE id = ?",
            (route_id,),
        ).fetchone()

        assert restored == original

    run_alembic("upgrade", "head")
    run_alembic("check")
