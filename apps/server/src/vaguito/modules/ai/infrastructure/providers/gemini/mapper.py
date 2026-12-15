from google.genai.types import Model as GeminiModel

from vaguito.modules.ai.domain.discovery import DiscoveredModel
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.provider_errors import (
    ProviderResponseError,
)


def resolve_capabilities(
    operations: tuple[str, ...],
) -> tuple[str, ...]:
    capabilities: set[str] = set()

    if "embedContent" in operations:
        capabilities.add(ModelCapability.EMBEDDINGS)

    return tuple(sorted(capabilities))


def map_gemini_model(
    model: GeminiModel,
) -> DiscoveredModel:
    if model.name is None or not model.name.strip():
        raise ProviderResponseError("Gemini returned a model without an identifier.")

    external_id = model.name.strip()

    display_name = (model.display_name or external_id).strip()

    operations = tuple(sorted(set(model.supported_actions or [])))

    try:
        return DiscoveredModel(
            external_id=external_id,
            display_name=display_name or external_id,
            supported_operations=operations,
            capabilities=resolve_capabilities(operations),
            input_token_limit=model.input_token_limit,
            output_token_limit=model.output_token_limit,
        )
    except DomainValidationError:
        raise ProviderResponseError("Gemini returned invalid model metadata.") from None
