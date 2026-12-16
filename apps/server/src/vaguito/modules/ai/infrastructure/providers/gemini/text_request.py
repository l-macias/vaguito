import re
from dataclasses import dataclass

from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    MessageRole,
    TextGenerationRequest,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import (
    GeminiTextProfile,
    GeminiThinkingMode,
)

GEMINI_API_ORIGIN = "https://generativelanguage.googleapis.com"

MODEL_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}")


@dataclass(frozen=True, slots=True, kw_only=True)
class GeminiHTTPRequest:
    url: str
    payload: dict[str, object]


def normalize_model_identifier(
    external_id: str,
) -> str:
    identifier = external_id.removeprefix(
        "models/",
    )

    if (
        MODEL_IDENTIFIER_PATTERN.fullmatch(
            identifier,
        )
        is None
    ):
        raise ExecutionConfigurationError("Invalid Gemini model identifier.")

    return identifier


def build_thinking_config(
    profile: GeminiTextProfile,
) -> dict[str, object] | None:
    match profile.thinking_mode:
        case GeminiThinkingMode.NONE:
            return None

        case GeminiThinkingMode.BUDGET:
            budget = profile.thinking_budget

            if budget is None:
                raise ExecutionConfigurationError("Missing Gemini thinking budget.")

            return {
                "thinkingBudget": budget,
                "includeThoughts": False,
            }

        case GeminiThinkingMode.LEVEL:
            level = profile.thinking_level

            if level is None:
                raise ExecutionConfigurationError("Missing Gemini thinking level.")

            return {
                "thinkingLevel": level.value,
                "includeThoughts": False,
            }


def build_gemini_request(
    target: ExecutionTarget,
    request: TextGenerationRequest,
    profile: GeminiTextProfile,
) -> GeminiHTTPRequest:
    if (
        profile.provider_slug != target.provider.slug
        or profile.external_id != target.model.external_id
        or target.provider.adapter != "gemini"
    ):
        raise ExecutionConfigurationError("Gemini profile does not match execution target.")

    if request.max_output_tokens > profile.max_generation_tokens:
        raise ExecutionConfigurationError("Requested generation exceeds Gemini profile limit.")

    thinking_budget = profile.thinking_budget

    if (
        profile.thinking_mode == GeminiThinkingMode.BUDGET
        and thinking_budget is not None
        and thinking_budget >= request.max_output_tokens
    ):
        raise ExecutionConfigurationError("Thinking budget leaves no response capacity.")

    identifier = normalize_model_identifier(
        target.model.external_id,
    )

    url = f"{GEMINI_API_ORIGIN}/{profile.api_version.value}/models/{identifier}:generateContent"

    contents: list[dict[str, object]] = []

    for message in request.messages:
        role = "user" if message.role == MessageRole.USER else "model"

        contents.append(
            {
                "role": role,
                "parts": [
                    {
                        "text": message.content,
                    }
                ],
            }
        )

    generation_config: dict[str, object] = {
        "candidateCount": 1,
        "maxOutputTokens": request.max_output_tokens,
        "responseMimeType": "text/plain",
    }

    thinking_config = build_thinking_config(
        profile,
    )

    if thinking_config is not None:
        generation_config["thinkingConfig"] = thinking_config

    payload: dict[str, object] = {
        "contents": contents,
        "generationConfig": generation_config,
    }

    if request.system_instruction is not None:
        payload["systemInstruction"] = {
            "parts": [
                {
                    "text": request.system_instruction,
                }
            ],
        }

    return GeminiHTTPRequest(
        url=url,
        payload=payload,
    )
