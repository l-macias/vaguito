from google.genai.errors import APIError

from vaguito.modules.ai.domain.provider_errors import (
    ProviderAuthenticationError,
    ProviderError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderUnavailableError,
)


def translate_gemini_error(
    error: APIError,
) -> ProviderError:
    status_code = error.code

    if status_code in (401, 403):
        return ProviderAuthenticationError("Gemini rejected provider authentication or access.")

    if status_code == 429:
        return ProviderRateLimitError("Gemini request limit exceeded.")

    if status_code >= 500:
        return ProviderUnavailableError("Gemini is temporarily unavailable.")

    return ProviderResponseError("Gemini rejected the provider request.")
