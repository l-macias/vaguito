from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from google.genai.types import Model as GeminiModel
from vaguito.modules.ai.domain.entities import Provider
from vaguito.modules.ai.domain.provider_errors import (
    ProviderConfigurationError,
    ProviderResponseError,
    ProviderTimeoutError,
)
from vaguito.modules.ai.infrastructure.providers.gemini.adapter import (
    GeminiDiscoveryAdapter,
)


class FakeCredentials:
    def resolve(self, reference: str) -> str:
        return "test-secret"


def create_provider() -> Provider:
    return Provider(
        slug="test-google",
        display_name="Test Google",
        adapter="gemini",
        credential_ref="VAGUITO_SECRET_TEST",
    )


def create_adapter() -> GeminiDiscoveryAdapter:
    return GeminiDiscoveryAdapter(
        credentials=FakeCredentials(),
        timeout_seconds=10,
    )


async def model_stream(
    *models: GeminiModel,
) -> AsyncGenerator[GeminiModel, None]:
    for model in models:
        yield model


@pytest.fixture
def client() -> MagicMock:
    instance = MagicMock()

    instance.aio.models.list = AsyncMock()
    instance.aio.aclose = AsyncMock()

    return instance


async def test_discover_models(
    client: MagicMock,
) -> None:
    client.aio.models.list.return_value = model_stream(
        GeminiModel(name="models/second"),
        GeminiModel(name="models/first"),
        GeminiModel(name="models/first"),
    )

    with patch(
        "vaguito.modules.ai.infrastructure.providers.gemini.adapter.genai.Client",
        return_value=client,
    ):
        models = await create_adapter().discover_models(
            create_provider(),
        )

    assert [model.external_id for model in models] == [
        "models/first",
        "models/second",
    ]

    client.aio.aclose.assert_awaited_once()
    client.close.assert_called_once()


async def test_empty_catalog_is_rejected(
    client: MagicMock,
) -> None:
    client.aio.models.list.return_value = model_stream()

    with (
        patch(
            "vaguito.modules.ai.infrastructure.providers.gemini.adapter.genai.Client",
            return_value=client,
        ),
        pytest.raises(ProviderResponseError),
    ):
        await create_adapter().discover_models(
            create_provider(),
        )

    client.aio.aclose.assert_awaited_once()


async def test_timeout_is_translated(
    client: MagicMock,
) -> None:
    client.aio.models.list.side_effect = TimeoutError()

    with (
        patch(
            "vaguito.modules.ai.infrastructure.providers.gemini.adapter.genai.Client",
            return_value=client,
        ),
        pytest.raises(ProviderTimeoutError),
    ):
        await create_adapter().discover_models(
            create_provider(),
        )

    client.aio.aclose.assert_awaited_once()


async def test_missing_credential_reference() -> None:
    provider = Provider(
        slug="test",
        display_name="Test",
        adapter="gemini",
    )

    with pytest.raises(ProviderConfigurationError):
        await create_adapter().discover_models(provider)


async def test_wrong_adapter_is_rejected() -> None:
    provider = Provider(
        slug="test",
        display_name="Test",
        adapter="different",
    )

    with pytest.raises(ProviderConfigurationError):
        await create_adapter().discover_models(provider)


@pytest.mark.parametrize("timeout", [0.0, -1.0, float("inf")])
def test_invalid_timeout_is_rejected(
    timeout: float,
) -> None:
    with pytest.raises(ProviderConfigurationError):
        GeminiDiscoveryAdapter(
            credentials=FakeCredentials(),
            timeout_seconds=timeout,
        )
