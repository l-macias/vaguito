import pytest
from google.genai.types import Model as GeminiModel
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.provider_errors import (
    ProviderResponseError,
)
from vaguito.modules.ai.infrastructure.providers.gemini.mapper import (
    map_gemini_model,
)


def test_model_metadata_mapping() -> None:
    raw = GeminiModel(
        name="models/example-model",
        display_name="Example Model",
        supported_actions=["generateContent"],
        input_token_limit=10000,
        output_token_limit=1000,
    )

    model = map_gemini_model(raw)

    assert model.external_id == "models/example-model"
    assert model.display_name == "Example Model"
    assert model.input_token_limit == 10000
    assert model.output_token_limit == 1000
    assert model.supported_operations == ("generateContent",)


def test_embedding_capability_is_recognized() -> None:
    raw = GeminiModel(
        name="models/example",
        supported_actions=["embedContent"],
    )

    model = map_gemini_model(raw)

    assert ModelCapability.EMBEDDINGS in model.capabilities


def test_missing_display_name_uses_identifier() -> None:
    raw = GeminiModel(
        name="models/example",
    )

    model = map_gemini_model(raw)

    assert model.display_name == "models/example"


def test_missing_identifier_is_rejected() -> None:
    raw = GeminiModel()

    with pytest.raises(ProviderResponseError):
        map_gemini_model(raw)


def test_duplicate_operations_are_removed() -> None:
    raw = GeminiModel(
        name="models/example",
        supported_actions=[
            "embedContent",
            "embedContent",
        ],
    )

    model = map_gemini_model(raw)

    assert model.supported_operations == ("embedContent",)


def test_capabilities_are_not_inferred_from_names() -> None:
    raw = GeminiModel(
        name="models/example-live-flash-pro",
    )

    model = map_gemini_model(raw)

    assert model.capabilities == ()
