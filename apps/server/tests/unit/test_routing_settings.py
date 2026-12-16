import pytest
from pydantic import ValidationError
from vaguito.modules.ai.infrastructure.routing_settings import RoutingSettings


def test_default_limit() -> None:
    assert RoutingSettings().ai_routing_max_candidates == 100


@pytest.mark.parametrize("value", ["1", "256"])
def test_environment_limit(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("VAGUITO_AI_ROUTING_MAX_CANDIDATES", value)
    assert RoutingSettings().ai_routing_max_candidates == int(value)


@pytest.mark.parametrize("value", ["0", "-1", "257", "1.5", "true", "invalid"])
def test_invalid_environment_limit(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("VAGUITO_AI_ROUTING_MAX_CANDIDATES", value)
    with pytest.raises(ValidationError):
        RoutingSettings()
