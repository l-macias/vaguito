import asyncio
from collections.abc import Callable

import httpx

from vaguito.modules.ai.application.execution_registry import (
    PreparedTextExecution,
)
from vaguito.modules.ai.domain.discovery import CredentialResolver
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
    ExecutionProviderError,
    ExecutionResponseError,
    ExecutionTimeoutError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    TextGenerationRequest,
    TextGenerationResponse,
)
from vaguito.modules.ai.domain.provider_errors import (
    ProviderAuthenticationError,
    ProviderRateLimitError,
    ProviderUnavailableError,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_request import (
    GeminiHTTPRequest,
    build_gemini_request,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_response import (
    parse_gemini_response,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import (
    GeminiTextProfileRegistry,
    validate_transport_timeout,
)

type TransportFactory = Callable[
    [],
    httpx.AsyncBaseTransport,
]


def build_gemini_transport() -> httpx.AsyncBaseTransport:
    return httpx.AsyncHTTPTransport(
        retries=0,
        trust_env=False,
    )


def validate_http_status(
    status_code: int,
) -> None:
    if status_code == 200:
        return

    if status_code in (401, 403):
        raise ProviderAuthenticationError("Gemini authentication or authorization failed.")

    if status_code == 429:
        raise ProviderRateLimitError("Gemini rejected the request due to a rate limit.")

    if status_code >= 500:
        raise ProviderUnavailableError("Gemini service is unavailable.")

    raise ExecutionProviderError(f"Gemini rejected the request with HTTP {status_code}.")


class GeminiTextAdapter:
    adapter = "gemini"

    def __init__(
        self,
        *,
        credentials: CredentialResolver,
        profiles: GeminiTextProfileRegistry,
        timeout_seconds: float,
        max_response_bytes: int,
        transport_factory: TransportFactory = (build_gemini_transport),
    ) -> None:
        validate_transport_timeout(
            timeout_seconds,
        )

        if max_response_bytes <= 0:
            raise ExecutionConfigurationError("Gemini response byte limit must be positive.")

        self._credentials = credentials
        self._profiles = profiles
        self._timeout_seconds = timeout_seconds
        self._max_response_bytes = max_response_bytes
        self._transport_factory = transport_factory

    def prepare(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> PreparedTextExecution:
        profile = self._profiles.resolve(
            target,
        )

        prepared = build_gemini_request(
            target,
            request,
            profile,
        )

        credential_ref = target.provider.credential_ref

        if credential_ref is None:
            raise ExecutionConfigurationError("Gemini execution requires a credential reference.")

        api_key = self._credentials.resolve(
            credential_ref,
        )

        if (
            not api_key
            or api_key != api_key.strip()
            or not api_key.isascii()
            or any(ord(character) < 33 or ord(character) > 126 for character in api_key)
        ):
            raise ExecutionConfigurationError("Gemini credential has an invalid format.")

        executed = False

        async def execute() -> TextGenerationResponse:
            nonlocal executed

            if executed:
                raise ExecutionConfigurationError(
                    "Prepared Gemini execution has already been used."
                )

            executed = True

            return await self._execute_prepared(
                prepared,
                api_key,
            )

        return execute

    async def generate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TextGenerationResponse:
        execute = self.prepare(
            target,
            request,
        )

        return await execute()

    async def _read_response(
        self,
        response: httpx.Response,
    ) -> bytes:
        buffer = bytearray()

        async for chunk in response.aiter_bytes():
            remaining = self._max_response_bytes - len(buffer)

            if len(chunk) > remaining:
                raise ExecutionResponseError("Gemini response exceeds its byte limit.")

            buffer.extend(chunk)

        return bytes(buffer)

    async def _execute_prepared(
        self,
        prepared: GeminiHTTPRequest,
        api_key: str,
    ) -> TextGenerationResponse:
        try:
            async with (
                asyncio.timeout(
                    self._timeout_seconds,
                ),
                httpx.AsyncClient(
                    transport=self._transport_factory(),
                    timeout=httpx.Timeout(
                        self._timeout_seconds,
                    ),
                    follow_redirects=False,
                    trust_env=False,
                ) as client,
                client.stream(
                    "POST",
                    prepared.url,
                    headers={
                        "x-goog-api-key": api_key,
                        "Accept": "application/json",
                        "Accept-Encoding": "identity",
                    },
                    json=prepared.payload,
                ) as response,
            ):
                validate_http_status(
                    response.status_code,
                )

                content_type = (
                    response.headers.get(
                        "content-type",
                        "",
                    )
                    .partition(";")[0]
                    .strip()
                    .lower()
                )

                if content_type != "application/json":
                    raise ExecutionResponseError("Unexpected Gemini response content type.")

                body = await self._read_response(
                    response,
                )

        except (
            TimeoutError,
            httpx.TimeoutException,
        ):
            raise ExecutionTimeoutError("Gemini text execution timed out.") from None

        except httpx.HTTPError:
            raise ProviderUnavailableError("Gemini transport failed.") from None

        return parse_gemini_response(
            body,
        )
