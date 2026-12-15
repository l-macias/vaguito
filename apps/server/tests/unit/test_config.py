import pytest
from pydantic import ValidationError
from vaguito.core.config import Settings


def test_valid_port_is_accepted(
    settings_class: type[Settings],
) -> None:
    settings = settings_class(port=9000)

    assert settings.port == 9000


@pytest.mark.parametrize("port", [0, -1, 65536])
def test_invalid_port_is_rejected(
    settings_class: type[Settings],
    port: int,
) -> None:
    with pytest.raises(ValidationError):
        settings_class(port=port)


def test_free_ai_policy(
    settings_class: type[Settings],
) -> None:
    settings = settings_class()

    assert settings.ai_free_only is True


def test_gemini_model_is_configurable(
    settings_class: type[Settings],
) -> None:
    settings = settings_class(
        gemini_model="test-model",
    )

    assert settings.gemini_model == "test-model"


def test_no_ai_model_configured_by_default(
    settings_class: type[Settings],
) -> None:
    settings = settings_class()

    assert settings.gemini_model is None
    assert settings.gemini_live_model is None
    assert settings.gemini_api_key is None
