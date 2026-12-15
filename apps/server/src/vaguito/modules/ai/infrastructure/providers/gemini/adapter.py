import asyncio

import httpx
from google import genai
from google.genai.errors import APIError

from vaguito.modules.ai.domain.discovery import (
    CredentialResolver,
    DiscoveredModel,
)
from vaguito.modules.ai.domain.entities import Provider
from vaguito.modules.ai.domain.provider_errors import (
    ProviderConfigurationError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from vaguito.modules.ai.infrastructure.providers.gemini.errors import (
    translate_gemini_error,
)
from vaguito.modules.ai.infrastructure.providers.gemini.mapper import (
    map_gemini_model,
)


class GeminiDiscoveryAdapter:
    def __init__(
        self,
        credentials: CredentialResolver,
        timeout_seconds: float,
    ) -> None:
        if not 0 < timeout_seconds < float("inf"):
            raise ProviderConfigurationError("Provider timeout must be positive and finite.")

        self._credentials = credentials
        self._timeout_seconds = timeout_seconds

    @property
    def adapter(self) -> str:
        return "gemini"

    async def discover_models(
        self,
        provider: Provider,
    ) -> tuple[DiscoveredModel, ...]:
        if provider.adapter != self.adapter:
            raise ProviderConfigurationError("Provider adapter does not match Gemini.")

        if provider.credential_ref is None:
            raise ProviderConfigurationError("Gemini requires a credential reference.")

        api_key = self._credentials.resolve(
            provider.credential_ref,
        )

        models: dict[str, DiscoveredModel] = {}

        try:
            async with asyncio.timeout(self._timeout_seconds):
                client = genai.Client(
                    api_key=api_key,
                    vertexai=False,
                )

                try:
                    pager = await client.aio.models.list()

                    async for raw_model in pager:
                        model = map_gemini_model(raw_model)

                        models[model.external_id] = model

                finally:
                    try:
                        await client.aio.aclose()
                    finally:
                        client.close()

        except APIError as exc:
            raise translate_gemini_error(exc) from None

        except (TimeoutError, httpx.TimeoutException):
            raise ProviderTimeoutError("Gemini model discovery timed out.") from None

        except httpx.TransportError:
            raise ProviderUnavailableError("Gemini connection failed.") from None

        if not models:
            raise ProviderResponseError("Gemini returned an empty model catalog.")

        return tuple(
            sorted(
                models.values(),
                key=lambda model: model.external_id,
            )
        )
