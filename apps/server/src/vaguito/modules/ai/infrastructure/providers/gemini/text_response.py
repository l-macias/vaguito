from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
)

from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionResponseError,
)
from vaguito.modules.ai.domain.inference import (
    FinishReason,
    TextGenerationResponse,
    TokenUsage,
)

type TokenCount = Annotated[
    int,
    Field(
        ge=0,
        le=2_147_483_647,
    ),
]


class GeminiResponseSchema(BaseModel):
    model_config = ConfigDict(
        extra="ignore",
        strict=True,
        frozen=True,
    )


class GeminiPart(GeminiResponseSchema):
    text: str | None = None
    thought: bool = False

    function_call: object | None = Field(
        default=None,
        alias="functionCall",
    )

    executable_code: object | None = Field(
        default=None,
        alias="executableCode",
    )

    code_execution_result: object | None = Field(
        default=None,
        alias="codeExecutionResult",
    )

    inline_data: object | None = Field(
        default=None,
        alias="inlineData",
    )

    file_data: object | None = Field(
        default=None,
        alias="fileData",
    )


class GeminiContent(GeminiResponseSchema):
    parts: list[GeminiPart] = Field(
        default_factory=list[GeminiPart],
    )

    role: str | None = None


class GeminiCandidate(GeminiResponseSchema):
    content: GeminiContent | None = None

    finish_reason: str | None = Field(
        default=None,
        alias="finishReason",
    )


class GeminiPromptFeedback(GeminiResponseSchema):
    block_reason: str | None = Field(
        default=None,
        alias="blockReason",
    )


class GeminiUsageMetadata(GeminiResponseSchema):
    total_tokens: TokenCount | None = Field(
        default=None,
        alias="totalTokenCount",
    )

    prompt_tokens: TokenCount | None = Field(
        default=None,
        alias="promptTokenCount",
    )

    candidate_tokens: TokenCount | None = Field(
        default=None,
        alias="candidatesTokenCount",
    )

    thought_tokens: TokenCount | None = Field(
        default=None,
        alias="thoughtsTokenCount",
    )

    tool_prompt_tokens: TokenCount | None = Field(
        default=None,
        alias="toolUsePromptTokenCount",
    )

    cached_tokens: TokenCount | None = Field(
        default=None,
        alias="cachedContentTokenCount",
    )


class GeminiGenerateContentResponse(
    GeminiResponseSchema,
):
    candidates: list[GeminiCandidate] = Field(
        default_factory=list[GeminiCandidate],
    )

    prompt_feedback: GeminiPromptFeedback | None = Field(
        default=None,
        alias="promptFeedback",
    )

    usage_metadata: GeminiUsageMetadata | None = Field(
        default=None,
        alias="usageMetadata",
    )


def map_usage(
    metadata: GeminiUsageMetadata | None,
) -> TokenUsage | None:
    if metadata is None or metadata.total_tokens is None:
        return None

    components = (
        (metadata.prompt_tokens or 0)
        + (metadata.candidate_tokens or 0)
        + (metadata.thought_tokens or 0)
        + (metadata.tool_prompt_tokens or 0)
    )

    if components > metadata.total_tokens:
        raise ExecutionResponseError("Gemini usage metadata is inconsistent.")

    if (
        metadata.cached_tokens is not None
        and metadata.prompt_tokens is not None
        and metadata.cached_tokens > metadata.prompt_tokens
    ):
        raise ExecutionResponseError("Gemini cached token metadata is inconsistent.")

    return TokenUsage(
        total_tokens=metadata.total_tokens,
        input_tokens=metadata.prompt_tokens,
        output_tokens=metadata.candidate_tokens,
    )


def map_finish_reason(
    reason: str | None,
) -> FinishReason:
    match reason:
        case "STOP":
            return FinishReason.STOP

        case "MAX_TOKENS":
            return FinishReason.MAX_TOKENS

        case "SAFETY" | "BLOCKLIST" | "PROHIBITED_CONTENT" | "SPII" | "RECITATION":
            return FinishReason.SAFETY

        case "OTHER":
            return FinishReason.OTHER

        case _:
            raise ExecutionResponseError("Unsupported Gemini finish reason.")


def extract_candidate_text(
    candidate: GeminiCandidate,
) -> str:
    if candidate.content is None:
        return ""

    if candidate.content.role not in (
        None,
        "model",
    ):
        raise ExecutionResponseError("Unexpected Gemini response role.")

    fragments: list[str] = []

    for part in candidate.content.parts:
        unsupported = (
            part.function_call,
            part.executable_code,
            part.code_execution_result,
            part.inline_data,
            part.file_data,
        )

        if any(value is not None for value in unsupported):
            raise ExecutionResponseError("Gemini returned unsupported content.")

        if part.thought:
            continue

        if part.text is not None:
            fragments.append(
                part.text,
            )

    return "".join(fragments)


def parse_gemini_response(
    body: bytes,
) -> TextGenerationResponse:
    try:
        response = GeminiGenerateContentResponse.model_validate_json(
            body,
        )

    except ValidationError:
        raise ExecutionResponseError("Invalid Gemini response structure.") from None

    usage = map_usage(
        response.usage_metadata,
    )

    if not response.candidates:
        feedback = response.prompt_feedback

        if (
            feedback is not None
            and feedback.block_reason is not None
            and feedback.block_reason != "BLOCK_REASON_UNSPECIFIED"
        ):
            return TextGenerationResponse(
                text="",
                finish_reason=FinishReason.SAFETY,
                usage=usage,
            )

        raise ExecutionResponseError("Gemini returned no response candidates.")

    if len(response.candidates) != 1:
        raise ExecutionResponseError("Unexpected Gemini candidate count.")

    candidate = response.candidates[0]

    finish_reason = map_finish_reason(
        candidate.finish_reason,
    )

    text = extract_candidate_text(
        candidate,
    )

    if finish_reason == FinishReason.SAFETY:
        text = ""

    try:
        return TextGenerationResponse(
            text=text,
            finish_reason=finish_reason,
            usage=usage,
        )

    except DomainValidationError:
        raise ExecutionResponseError("Invalid Gemini text generation result.") from None
