from dataclasses import replace

import httpx
import pytest
from vaguito.core.config import get_settings
from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
)
from vaguito.modules.ai.domain.entities import Model, Provider
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    FinishReason,
    MessageRole,
    TextGenerationRequest,
    TextGenerationResponse,
    TextMessage,
    TokenUsage,
)
from vaguito.modules.ai.infrastructure.execution_composition import (
    build_gemini_execution_registry,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_adapter import (
    GeminiTextAdapter,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import (
    GeminiAPIVersion,
    GeminiExecutionSettings,
    GeminiTextProfile,
    GeminiTextProfileRegistry,
    GeminiThinkingMode,
)
from vaguito.modules.ai.infrastructure.token_estimation_settings import (
    TokenEstimationSettings,
)

PROFILE = GeminiTextProfile(
    provider_slug="preflight-provider",
    external_id="models/preflight-model",
    api_version=GeminiAPIVersion.V1BETA,
    max_generation_tokens=128,
    thinking_mode=GeminiThinkingMode.NONE,
)


class SimulatedCredentials:
    def __init__(self) -> None:
        self.calls = 0
        self.key = "simulated-key"

    def resolve(
        self,
        reference: str,
    ) -> str:
        self.calls += 1

        return self.key


class SimulatedAdapter:
    adapter = "test"

    def __init__(self) -> None:
        self.calls = 0

    async def generate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TextGenerationResponse:
        self.calls += 1

        return TextGenerationResponse(
            text="Simulated response",
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(total_tokens=10),
        )


class SimulatedTransport:
    def __init__(self) -> None:
        self.factory_calls = 0
        self.requests: list[httpx.Request] = []

    def build(self) -> httpx.AsyncBaseTransport:
        self.factory_calls += 1

        return httpx.MockTransport(
            self.handle,
        )

    def handle(
        self,
        request: httpx.Request,
    ) -> httpx.Response:
        self.requests.append(
            request,
        )

        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [{"text": "Hello"}],
                        },
                        "finishReason": "STOP",
                    },
                ],
                "usageMetadata": {
                    "totalTokenCount": 20,
                },
            },
        )


def example_target() -> ExecutionTarget:
    provider = Provider(
        slug=PROFILE.provider_slug,
        display_name="Preflight Provider",
        adapter="gemini",
        credential_ref="VAGUITO_SECRET_TEST",
    )

    model = Model(
        provider_id=provider.id,
        external_id=PROFILE.external_id,
        display_name="Preflight Model",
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
        max_output_tokens=32,
    )


def build_adapter(
    credentials: SimulatedCredentials,
    transport: SimulatedTransport,
) -> GeminiTextAdapter:
    return GeminiTextAdapter(
        credentials=credentials,
        profiles=GeminiTextProfileRegistry(
            (PROFILE,),
        ),
        timeout_seconds=5.0,
        max_response_bytes=4096,
        transport_factory=transport.build,
    )


def test_strict_registry_requires_preflight() -> None:
    registry = ExecutionRegistry(
        require_preflight=True,
    )

    with pytest.raises(
        ExecutionConfigurationError,
        match="preflight",
    ):
        registry.register_text(
            SimulatedAdapter(),
        )

    assert registry.list_text_adapters() == ()


def test_operational_registry_is_strict_when_disabled() -> None:
    registry = build_gemini_execution_registry(
        get_settings(),
        GeminiExecutionSettings(),
        TokenEstimationSettings(),
    )

    with pytest.raises(
        ExecutionConfigurationError,
        match="preflight",
    ):
        registry.register_text(
            SimulatedAdapter(),
        )


async def test_legacy_adapter_remains_compatible() -> None:
    registry = ExecutionRegistry()

    adapter = SimulatedAdapter()

    registry.register_text(adapter)

    prepared = registry.prepare_text(
        "test",
        example_target(),
        example_request(),
    )

    assert adapter.calls == 0

    response = await prepared()

    assert response.text == "Simulated response"
    assert adapter.calls == 1


async def test_preflight_does_not_open_transport() -> None:
    credentials = SimulatedCredentials()
    transport = SimulatedTransport()

    adapter = build_adapter(
        credentials,
        transport,
    )

    registry = ExecutionRegistry(
        require_preflight=True,
    )

    registry.register_text(
        adapter,
        prepare=adapter.prepare,
    )

    prepared = registry.prepare_text(
        "gemini",
        example_target(),
        example_request(),
    )

    assert credentials.calls == 1
    assert transport.factory_calls == 0
    assert transport.requests == []

    result = await prepared()

    assert result.text == "Hello"
    assert credentials.calls == 1
    assert transport.factory_calls == 1
    assert len(transport.requests) == 1


async def test_prepared_execution_uses_resolved_credential() -> None:
    credentials = SimulatedCredentials()
    transport = SimulatedTransport()

    adapter = build_adapter(
        credentials,
        transport,
    )

    prepared = adapter.prepare(
        example_target(),
        example_request(),
    )

    credentials.key = "different-key"

    await prepared()

    assert credentials.calls == 1

    assert transport.requests[0].headers["x-goog-api-key"] == "simulated-key"


async def test_prepared_execution_cannot_be_reused() -> None:
    transport = SimulatedTransport()

    adapter = build_adapter(
        SimulatedCredentials(),
        transport,
    )

    prepared = adapter.prepare(
        example_target(),
        example_request(),
    )

    await prepared()

    with pytest.raises(
        ExecutionConfigurationError,
        match="already been used",
    ):
        await prepared()

    assert len(transport.requests) == 1
    assert transport.factory_calls == 1


@pytest.mark.parametrize(
    "key",
    [
        "",
        " ",
        "key with spaces",
        "key\nvalue",
        "key\rvalue",
        "key\tvalue",
        "key\x00value",
        "keyé",
    ],
)
def test_invalid_credentials_prevent_preparation(
    key: str,
) -> None:
    credentials = SimulatedCredentials()
    credentials.key = key

    transport = SimulatedTransport()

    adapter = build_adapter(
        credentials,
        transport,
    )

    with pytest.raises(
        ExecutionConfigurationError,
        match="credential",
    ):
        adapter.prepare(
            example_target(),
            example_request(),
        )

    assert transport.factory_calls == 0
    assert transport.requests == []


def test_invalid_generation_budget_prevents_preparation() -> None:
    credentials = SimulatedCredentials()
    transport = SimulatedTransport()

    adapter = build_adapter(
        credentials,
        transport,
    )

    request = replace(
        example_request(),
        max_output_tokens=129,
    )

    with pytest.raises(
        ExecutionConfigurationError,
        match="generation",
    ):
        adapter.prepare(
            example_target(),
            request,
        )

    assert credentials.calls == 0
    assert transport.factory_calls == 0


def test_missing_profile_prevents_preparation() -> None:
    credentials = SimulatedCredentials()
    transport = SimulatedTransport()

    adapter = build_adapter(
        credentials,
        transport,
    )

    target = example_target()

    target = replace(
        target,
        model=replace(
            target.model,
            external_id="models/unknown",
        ),
    )

    with pytest.raises(
        ExecutionConfigurationError,
        match="profile",
    ):
        adapter.prepare(
            target,
            example_request(),
        )

    assert credentials.calls == 0
    assert transport.factory_calls == 0
