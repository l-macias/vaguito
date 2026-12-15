import os
import subprocess
import sys
from collections.abc import AsyncGenerator, Iterator
from pathlib import Path

import pytest
from pydantic_settings import SettingsConfigDict
from sqlalchemy.ext.asyncio import AsyncSession
from vaguito.core.config import Settings, get_settings
from vaguito.infrastructure.database.engine import Database

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class IsolatedSettings(Settings):
    model_config = SettingsConfigDict(**(Settings.model_config | {"env_file": None}))


@pytest.fixture
def settings_class(
    monkeypatch: pytest.MonkeyPatch,
) -> type[Settings]:
    for key in tuple(os.environ):
        if key.upper().startswith("VAGUITO_"):
            monkeypatch.delenv(key, raising=False)

    return IsolatedSettings


@pytest.fixture(autouse=True)
def isolate_application_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[None]:
    for key in tuple(os.environ):
        if key.upper().startswith("VAGUITO_"):
            monkeypatch.delenv(key, raising=False)

    monkeypatch.chdir(tmp_path)

    monkeypatch.setenv(
        "VAGUITO_DATABASE_URL",
        f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}",
    )

    monkeypatch.setenv(
        "VAGUITO_ENVIRONMENT",
        "testing",
    )

    get_settings.cache_clear()

    try:
        yield
    finally:
        get_settings.cache_clear()


@pytest.fixture
def migrated_database(
    isolate_application_settings: None,
) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            str(PROJECT_ROOT / "alembic.ini"),
            "upgrade",
            "head",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert result.returncode == 0, f"Migration setup failed:\n{result.stdout}\n{result.stderr}"


@pytest.fixture
async def catalog_session(
    migrated_database: None,
) -> AsyncGenerator[AsyncSession, None]:
    database = Database(get_settings().database_url)

    try:
        async with database.session() as session:
            yield session
    finally:
        await database.close()
