import pytest
from pydantic_settings import SettingsConfigDict
from vaguito.core.config import Settings


class IsolatedSettings(Settings):
    model_config = SettingsConfigDict(**(Settings.model_config | {"env_file": None}))


@pytest.fixture
def settings_class(
    monkeypatch: pytest.MonkeyPatch,
) -> type[Settings]:
    import os

    for key in tuple(os.environ):
        if key.upper().startswith("VAGUITO_"):
            monkeypatch.delenv(key, raising=False)

    return IsolatedSettings
