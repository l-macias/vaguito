import pytest
from vaguito.modules.ai.application.provider_registry import (
    ProviderRegistry,
)
from vaguito.modules.ai.domain.discovery import DiscoveredModel
from vaguito.modules.ai.domain.entities import Provider
from vaguito.modules.ai.domain.provider_errors import (
    ProviderConfigurationError,
    ProviderNotRegisteredError,
)


class FakeProvider:
    def __init__(self, adapter: str) -> None:
        self._adapter = adapter

    @property
    def adapter(self) -> str:
        return self._adapter

    async def discover_models(
        self,
        provider: Provider,
    ) -> tuple[DiscoveredModel, ...]:
        return ()


def test_register_provider() -> None:
    registry = ProviderRegistry()
    provider = FakeProvider("test")

    registry.register(provider)

    assert registry.get("test") is provider
    assert registry.contains("test")


def test_duplicate_adapter_is_rejected() -> None:
    registry = ProviderRegistry()

    registry.register(FakeProvider("test"))

    with pytest.raises(ProviderConfigurationError):
        registry.register(FakeProvider("test"))


def test_unknown_adapter_is_rejected() -> None:
    registry = ProviderRegistry()

    with pytest.raises(ProviderNotRegisteredError):
        registry.get("missing")


def test_adapters_are_sorted() -> None:
    registry = ProviderRegistry()

    registry.register(FakeProvider("second"))
    registry.register(FakeProvider("first"))

    assert registry.list_adapters() == (
        "first",
        "second",
    )


def test_invalid_adapter_is_rejected() -> None:
    registry = ProviderRegistry()

    with pytest.raises(ProviderConfigurationError):
        registry.register(FakeProvider(""))
