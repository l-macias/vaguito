from pathlib import Path

import pytest
from pydantic import ValidationError
from vaguito.modules.ai.infrastructure.fallback_settings import FallbackSettings


@pytest.fixture(autouse=True)
def isolate_env_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(
        "VAGUITO_AI_FALLBACK_MAX_ATTEMPTS",
        raising=False,
    )


def test_default_attempt_limit() -> None:
    assert FallbackSettings().ai_fallback_max_attempts == 3


@pytest.mark.parametrize("value", ["1", "2", "256"])
def test_environment_attempt_limit(
    monkeypatch: pytest.MonkeyPatch,
    value: str,
) -> None:
    monkeypatch.setenv("VAGUITO_AI_FALLBACK_MAX_ATTEMPTS", value)
    assert FallbackSettings().ai_fallback_max_attempts == int(value)


@pytest.mark.parametrize("value", ["0", "-1", "257", "1.5", "invalid"])
def test_invalid_attempt_limit(
    monkeypatch: pytest.MonkeyPatch,
    value: str,
) -> None:
    monkeypatch.setenv("VAGUITO_AI_FALLBACK_MAX_ATTEMPTS", value)
    with pytest.raises(ValidationError):
        FallbackSettings()
