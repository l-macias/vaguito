from collections.abc import AsyncGenerator
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from google.genai.types import Model as GeminiModel
from vaguito.core.config import Settings
from vaguito.modules.ai.domain.entities import Provider
from vaguito.modules.ai.domain.provider_errors import (
    CredentialNotFoundError,
)
from vaguito.modules.ai.infrastructure.composition import (
    build_provider_registry,
)


async def model_stream() -> AsyncGenerator[GeminiModel, None]:
    yield GeminiModel(
        name="models/example-model",
        display_name="Example Model",
    )


def test_default_secret_file(
    settings_class: type[Settings],
) -> None:
    settings = settings_class()

    assert settings.ai_secrets_file == Path(".env.secrets")


def test_secret_file_is_configurable(
    settings_class: type[Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "VAGUITO_AI_SECRETS_FILE",
        "custom.secrets",
    )

    settings = settings_class()

    assert settings.ai_secrets_file == Path("custom.secrets")


async def test_composition_resolves_file_credential(
    settings_class: type[Settings],
    tmp_path: Path,
) -> None:
    secrets_file = tmp_path / ".env.secrets"

    secrets_file.write_text(
        "VAGUITO_SECRET_TEST=example-secret\n",
        encoding="utf-8",
    )

    settings = settings_class(
        ai_secrets_file=secrets_file,
    )

    registry = build_provider_registry(settings)

    provider = Provider(
        slug="test",
        display_name="Test Provider",
        adapter="gemini",
        credential_ref="VAGUITO_SECRET_TEST",
    )

    client = MagicMock()

    client.aio.models.list = AsyncMock(
        return_value=model_stream(),
    )

    client.aio.aclose = AsyncMock()

    with patch(
        "vaguito.modules.ai.infrastructure.providers.gemini.adapter.genai.Client",
        return_value=client,
    ) as client_factory:
        adapter = registry.get("gemini")

        models = await adapter.discover_models(provider)

    client_factory.assert_called_once_with(
        api_key="example-secret",
        vertexai=False,
    )

    assert len(models) == 1
    assert models[0].external_id == "models/example-model"

    client.aio.aclose.assert_awaited_once()
    client.close.assert_called_once()


async def test_missing_secret_prevents_external_connection(
    settings_class: type[Settings],
    tmp_path: Path,
) -> None:
    settings = settings_class(
        ai_secrets_file=tmp_path / "missing.secrets",
    )

    registry = build_provider_registry(settings)

    provider = Provider(
        slug="test",
        display_name="Test Provider",
        adapter="gemini",
        credential_ref="VAGUITO_SECRET_TEST",
    )

    with (
        patch(
            "vaguito.modules.ai.infrastructure.providers.gemini.adapter.genai.Client",
        ) as client_factory,
        pytest.raises(CredentialNotFoundError),
    ):
        adapter = registry.get("gemini")

        await adapter.discover_models(provider)

    client_factory.assert_not_called()
