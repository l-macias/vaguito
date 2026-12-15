from vaguito.modules.ai.domain.exceptions import AIDomainError


class ProviderError(AIDomainError):
    """Base exception for external AI providers."""


class ProviderConfigurationError(ProviderError):
    """The provider configuration is invalid."""


class ProviderNotRegisteredError(ProviderConfigurationError):
    """No adapter is registered for this provider."""


class CredentialNotFoundError(ProviderConfigurationError):
    """A required credential could not be resolved."""


class ProviderAuthenticationError(ProviderError):
    """The external provider rejected authentication."""


class ProviderRateLimitError(ProviderError):
    """The external provider rejected the request due to limits."""


class ProviderUnavailableError(ProviderError):
    """The external provider is temporarily unavailable."""


class ProviderTimeoutError(ProviderUnavailableError):
    """The external operation exceeded its timeout."""


class ProviderResponseError(ProviderError):
    """The provider returned an invalid or unexpected response."""
