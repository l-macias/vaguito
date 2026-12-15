import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic_settings import SettingsConfigDict
from vaguito.core.config import Settings, get_settings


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

    database_path = tmp_path / "test.db"

    monkeypatch.setenv(
        "VAGUITO_DATABASE_URL",
        f"sqlite+aiosqlite:///{database_path.as_posix()}",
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
