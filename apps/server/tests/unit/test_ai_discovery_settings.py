import pytest
from pydantic import ValidationError
from vaguito.core.config import Settings


def test_default_discovery_timeout(
    settings_class: type[Settings],
) -> None:
    settings = settings_class()

    assert settings.ai_discovery_timeout_seconds == 30.0


def test_discovery_timeout_is_configurable(
    settings_class: type[Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "VAGUITO_AI_DISCOVERY_TIMEOUT_SECONDS",
        "45",
    )

    settings = settings_class()

    assert settings.ai_discovery_timeout_seconds == 45.0


@pytest.mark.parametrize(
    "value",
    [0.0, -1.0, float("inf"), float("nan")],
)
def test_invalid_discovery_timeout_is_rejected(
    settings_class: type[Settings],
    value: float,
) -> None:
    with pytest.raises(ValidationError):
        settings_class(
            ai_discovery_timeout_seconds=value,
        )
