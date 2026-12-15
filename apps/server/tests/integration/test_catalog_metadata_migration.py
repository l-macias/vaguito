import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from uuid import uuid4

PROJECT_ROOT = Path(__file__).resolve().parents[4]

ALEMBIC_CONFIG = PROJECT_ROOT / "alembic.ini"

PREVIOUS_REVISION = "8e21c407bd62"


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


def test_metadata_migration_preserves_catalog(
    tmp_path: Path,
) -> None:
    run_alembic(
        "upgrade",
        PREVIOUS_REVISION,
    )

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
                "test",
                "Test Provider",
                "test",
                "{}",
            ),
        )

        connection.execute(
            """
            INSERT INTO ai_models (
                id, provider_id, external_id,
                display_name, capabilities,
                enabled, available
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                model_id,
                provider_id,
                "test-model",
                "Test Model",
                '["text"]',
                1,
                1,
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

    run_alembic("upgrade", "head")

    with closing(sqlite3.connect(database_path)) as connection:
        model = connection.execute(
            """
            SELECT
                id, source, enabled, available,
                supported_operations, discovered_at
            FROM ai_models
            WHERE id = ?
            """,
            (model_id,),
        ).fetchone()

        assert model == (
            model_id,
            "manual",
            1,
            1,
            "[]",
            None,
        )

        provider = connection.execute(
            """
            SELECT catalog_revision
            FROM ai_providers
            WHERE id = ?
            """,
            (provider_id,),
        ).fetchone()

        assert provider == (0,)

        route = connection.execute(
            """
            SELECT model_id
            FROM ai_routes
            WHERE id = ?
            """,
            (route_id,),
        ).fetchone()

        assert route == (model_id,)

        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []

    run_alembic("downgrade", PREVIOUS_REVISION)

    with closing(sqlite3.connect(database_path)) as connection:
        model = connection.execute(
            """
            SELECT id, enabled, available
            FROM ai_models
            WHERE id = ?
            """,
            (model_id,),
        ).fetchone()

        assert model == (model_id, 1, 1)

        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []

    run_alembic("upgrade", "head")
    run_alembic("check")
