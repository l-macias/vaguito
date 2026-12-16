import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import replace

import httpx
import pytest
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
    ExecutionProviderError,
    ExecutionResponseError,
    ExecutionTimeoutError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    MessageRole,
    TextGenerationRequest,
    TextMessage,
)
from vaguito.modules.ai.domain.provider_errors import (
    ProviderAuthenticationError,
    ProviderRateLimitError,
    ProviderUnavailableError,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_adapter import (
    GeminiTextAdapter,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import (
    GeminiAPIVersion,
    GeminiTextProfile,
    GeminiTextProfileRegistry,
    GeminiThinkingLevel,
    GeminiThinkingMode,
)

type SyncRequestHandler = Callable[
    [httpx.Request],
    httpx.Response,
]

type AsyncRequestHandler = Callable[
    [httpx.Request],
    Coroutine[None, None, httpx.Response],
]

type RequestHandler = SyncRequestHandler | AsyncRequestHandler

PROFILE = GeminiTextProfile(
    provider_slug="example",
    external_id="models/example",
    api_version=GeminiAPIVersion.V1BETA,
    max_generation_tokens=512,
    thinking_mode=GeminiThinkingMode.LEVEL,
    thinking_level=GeminiThinkingLevel.MINIMAL,
)


class FakeCredentials:
    def __init__(self) -> None:
        self.references: list[str] = []

    def resolve(
        self,
        reference: str,
    ) -> str:
        self.references.append(
            reference,
        )

        return "simulated-api-key"


def example_target() -> ExecutionTarget:
    provider = Provider(
        slug="example",
        display_name="Example Provider",
        adapter="gemini",
        credential_ref="VAGUITO_SECRET_TEST",
    )

    model = Model(
        provider_id=provider.id,
        external_id="models/example",
        display_name="Example Model",
    )

    return ExecutionTarget(
        provider=provider,
        model=model,
        catalog_revision=1,
    )


def example_request() -> TextGenerationRequest:
    return TextGenerationRequest(
        messages=(
            TextMessage(
                role=MessageRole.USER,
                content="Hello",
            ),
        ),
        max_output_tokens=128,
    )


def successful_response() -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [
                {
                    "content": {
                        "role": "model",
                        "parts": [
                            {"text": "Hello from Vaguito"},
                        ],
                    },
                    "finishReason": "STOP",
                }
            ],
            "usageMetadata": {
                "promptTokenCount": 20,
                "candidatesTokenCount": 30,
                "totalTokenCount": 50,
            },
        },
    )


def build_adapter(
    handler: RequestHandler,
    *,
    credentials: FakeCredentials | None = None,
    timeout_seconds: float = 5.0,
    max_response_bytes: int = 4096,
) -> GeminiTextAdapter:
    def transport_factory() -> httpx.AsyncBaseTransport:
        return httpx.MockTransport(
            handler,
        )

    return GeminiTextAdapter(
        credentials=(credentials if credentials is not None else FakeCredentials()),
        profiles=GeminiTextProfileRegistry(
            (PROFILE,),
        ),
        timeout_seconds=timeout_seconds,
        max_response_bytes=max_response_bytes,
        transport_factory=transport_factory,
    )


async def test_adapter_executes_single_http_request() -> None:
    requests: list[httpx.Request] = []

    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        requests.append(request)

        return successful_response()

    adapter = build_adapter(
        handler,
    )

    result = await adapter.generate(
        example_target(),
        example_request(),
    )

    assert len(requests) == 1
    assert requests[0].method == "POST"

    assert requests[0].url.host == "generativelanguage.googleapis.com"

    assert result.text == "Hello from Vaguito"
    assert result.usage is not None
    assert result.usage.total_tokens == 50


async def test_adapter_resolves_credentials() -> None:
    credentials = FakeCredentials()

    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "simulated-api-key"

        assert "simulated-api-key" not in str(request.url)

        return successful_response()

    adapter = build_adapter(
        handler,
        credentials=credentials,
    )

    await adapter.generate(
        example_target(),
        example_request(),
    )

    assert credentials.references == ["VAGUITO_SECRET_TEST"]


async def test_missing_credentials_prevent_http_request() -> None:
    calls = 0

    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        nonlocal calls

        calls += 1

        return successful_response()

    adapter = build_adapter(handler)

    target = example_target()

    target = replace(
        target,
        provider=replace(
            target.provider,
            credential_ref=None,
        ),
    )

    with pytest.raises(ExecutionConfigurationError):
        await adapter.generate(
            target,
            example_request(),
        )

    assert calls == 0


@pytest.mark.parametrize(
    ("status_code", "expected_error"),
    [
        (401, ProviderAuthenticationError),
        (403, ProviderAuthenticationError),
        (429, ProviderRateLimitError),
        (500, ProviderUnavailableError),
        (503, ProviderUnavailableError),
        (400, ExecutionProviderError),
        (404, ExecutionProviderError),
    ],
)
async def test_http_errors_do_not_retry(
    status_code: int,
    expected_error: type[Exception],
) -> None:
    calls = 0

    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        nonlocal calls

        calls += 1

        return httpx.Response(
            status_code,
            json={
                "error": {
                    "message": "private-provider-error",
                },
            },
        )

    adapter = build_adapter(
        handler,
    )

    with pytest.raises(
        expected_error,
    ) as exc:
        await adapter.generate(
            example_target(),
            example_request(),
        )

    assert calls == 1

    assert "private-provider-error" not in str(exc.value)


async def test_redirects_are_not_followed() -> None:
    calls = 0

    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        nonlocal calls

        calls += 1

        return httpx.Response(
            307,
            headers={
                "Location": "https://example.com/redirect",
            },
        )

    adapter = build_adapter(
        handler,
    )

    with pytest.raises(ExecutionProviderError):
        await adapter.generate(
            example_target(),
            example_request(),
        )

    assert calls == 1


async def test_connection_error_is_sanitized() -> None:
    calls = 0

    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        nonlocal calls

        calls += 1

        raise httpx.ConnectError(
            "private-connection-error",
            request=request,
        )

    adapter = build_adapter(
        handler,
    )

    with pytest.raises(
        ProviderUnavailableError,
    ) as exc:
        await adapter.generate(
            example_target(),
            example_request(),
        )

    assert calls == 1

    assert "private-connection-error" not in str(exc.value)


async def test_http_timeout_does_not_retry() -> None:
    calls = 0

    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        nonlocal calls

        calls += 1

        raise httpx.ReadTimeout(
            "private-timeout",
            request=request,
        )

    adapter = build_adapter(
        handler,
    )

    with pytest.raises(ExecutionTimeoutError):
        await adapter.generate(
            example_target(),
            example_request(),
        )

    assert calls == 1


async def test_overall_timeout_is_enforced() -> None:
    async def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        await asyncio.sleep(1.0)

        return successful_response()

    adapter = build_adapter(
        handler,
        timeout_seconds=0.01,
    )

    with pytest.raises(ExecutionTimeoutError):
        await adapter.generate(
            example_target(),
            example_request(),
        )


async def test_response_size_limit() -> None:
    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "Content-Type": "application/json",
            },
            content=b"x" * 100,
        )

    adapter = build_adapter(
        handler,
        max_response_bytes=32,
    )

    with pytest.raises(
        ExecutionResponseError,
        match="byte limit",
    ):
        await adapter.generate(
            example_target(),
            example_request(),
        )


async def test_unexpected_content_type_is_rejected() -> None:
    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            200,
            text="Unexpected HTML response",
            headers={
                "Content-Type": "text/html",
            },
        )

    adapter = build_adapter(
        handler,
    )

    with pytest.raises(ExecutionResponseError):
        await adapter.generate(
            example_target(),
            example_request(),
        )


async def test_missing_usage_is_preserved() -> None:
    def handler(
        request: httpx.Request,
    ) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "Hello"},
                            ],
                        },
                        "finishReason": "STOP",
                    },
                ],
            },
        )

    adapter = build_adapter(handler)

    result = await adapter.generate(
        example_target(),
        example_request(),
    )

    assert result.usage is None
