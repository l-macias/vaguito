from vaguito.modules.ai.domain.discovery import ModelDiscoveryProvider
from vaguito.modules.ai.domain.provider_errors import (
    ProviderConfigurationError,
    ProviderNotRegisteredError,
)


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, ModelDiscoveryProvider] = {}

    def register(self, provider: ModelDiscoveryProvider) -> None:
        adapter = provider.adapter

        if not adapter or adapter != adapter.strip():
            raise ProviderConfigurationError("Invalid adapter identifier.")

        if adapter in self._providers:
            raise ProviderConfigurationError(f"Adapter '{adapter}' is already registered.")

        self._providers[adapter] = provider

    def get(self, adapter: str) -> ModelDiscoveryProvider:
        provider = self._providers.get(adapter)

        if provider is None:
            raise ProviderNotRegisteredError(f"Adapter '{adapter}' is not registered.")

        return provider

    def contains(self, adapter: str) -> bool:
        return adapter in self._providers

    def list_adapters(self) -> tuple[str, ...]:
        return tuple(sorted(self._providers))
