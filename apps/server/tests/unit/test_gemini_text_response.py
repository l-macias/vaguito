import json

import pytest
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionResponseError,
)
from vaguito.modules.ai.domain.inference import FinishReason
from vaguito.modules.ai.infrastructure.providers.gemini.text_response import (
    GeminiUsageMetadata,
    map_finish_reason,
    map_usage,
    parse_gemini_response,
)


def encode(
    value: object,
) -> bytes:
    return json.dumps(
        value,
    ).encode("utf-8")


def example_response(
    *,
    finish_reason: str = "STOP",
    usage: dict[str, object] | None = None,
) -> bytes:
    payload: dict[str, object] = {
        "candidates": [
            {
                "content": {
                    "role": "model",
                    "parts": [
                        {"text": "Hello from Vaguito"},
                    ],
                },
                "finishReason": finish_reason,
            }
        ],
    }

    if usage is not None:
        payload["usageMetadata"] = usage

    return encode(payload)


def test_valid_text_response() -> None:
    response = parse_gemini_response(
        example_response(
            usage={
                "promptTokenCount": 20,
                "candidatesTokenCount": 30,
                "totalTokenCount": 50,
            },
        ),
    )

    assert response.text == "Hello from Vaguito"
    assert response.finish_reason == FinishReason.STOP

    assert response.usage is not None
    assert response.usage.total_tokens == 50
    assert response.usage.input_tokens == 20
    assert response.usage.output_tokens == 30


def test_thinking_tokens_are_included_in_total() -> None:
    response = parse_gemini_response(
        example_response(
            usage={
                "promptTokenCount": 100,
                "candidatesTokenCount": 40,
                "thoughtsTokenCount": 200,
                "totalTokenCount": 340,
            },
        ),
    )

    assert response.usage is not None
    assert response.usage.total_tokens == 340


def test_cached_tokens_are_not_counted_twice() -> None:
    response = parse_gemini_response(
        example_response(
            usage={
                "promptTokenCount": 100,
                "cachedContentTokenCount": 80,
                "candidatesTokenCount": 20,
                "totalTokenCount": 120,
            },
        ),
    )

    assert response.usage is not None
    assert response.usage.total_tokens == 120


def test_missing_total_is_not_assumed_zero() -> None:
    response = parse_gemini_response(
        example_response(
            usage={
                "promptTokenCount": 20,
                "candidatesTokenCount": 30,
            },
        ),
    )

    assert response.usage is None


def test_missing_usage_remains_unknown() -> None:
    response = parse_gemini_response(
        example_response(),
    )

    assert response.usage is None


def test_known_zero_usage_is_preserved() -> None:
    metadata = GeminiUsageMetadata.model_validate(
        {
            "totalTokenCount": 0,
        }
    )

    usage = map_usage(
        metadata,
    )

    assert usage is not None
    assert usage.total_tokens == 0


def test_inconsistent_thinking_usage_is_rejected() -> None:
    with pytest.raises(ExecutionResponseError):
        parse_gemini_response(
            example_response(
                usage={
                    "promptTokenCount": 20,
                    "candidatesTokenCount": 30,
                    "thoughtsTokenCount": 50,
                    "totalTokenCount": 70,
                },
            ),
        )


def test_inconsistent_cached_usage_is_rejected() -> None:
    with pytest.raises(ExecutionResponseError):
        parse_gemini_response(
            example_response(
                usage={
                    "promptTokenCount": 20,
                    "cachedContentTokenCount": 30,
                    "totalTokenCount": 50,
                },
            ),
        )


@pytest.mark.parametrize(
    "value",
    [
        -1,
        True,
        "50",
        3.5,
        2_147_483_648,
    ],
)
def test_invalid_token_count_is_rejected(
    value: object,
) -> None:
    with pytest.raises(ExecutionResponseError):
        parse_gemini_response(
            example_response(
                usage={
                    "totalTokenCount": value,
                },
            ),
        )


@pytest.mark.parametrize(
    ("provider_reason", "expected"),
    [
        ("STOP", FinishReason.STOP),
        (
            "MAX_TOKENS",
            FinishReason.MAX_TOKENS,
        ),
        ("SAFETY", FinishReason.SAFETY),
        ("BLOCKLIST", FinishReason.SAFETY),
        ("RECITATION", FinishReason.SAFETY),
        ("OTHER", FinishReason.OTHER),
    ],
)
def test_finish_reason_mapping(
    provider_reason: str,
    expected: FinishReason,
) -> None:
    assert map_finish_reason(provider_reason) == expected


@pytest.mark.parametrize(
    "reason",
    [
        None,
        "CONTINUATION",
        "UNEXPECTED_TOOL_CALL",
        "FINISH_REASON_UNSPECIFIED",
    ],
)
def test_unknown_finish_reason_is_rejected(
    reason: str | None,
) -> None:
    with pytest.raises(ExecutionResponseError):
        map_finish_reason(reason)


def test_multiple_text_parts_are_joined() -> None:
    response = parse_gemini_response(
        encode(
            {
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {"text": "Hello "},
                                {"text": "world"},
                            ],
                        },
                        "finishReason": "STOP",
                    }
                ]
            }
        ),
    )

    assert response.text == "Hello world"


def test_thought_parts_are_not_returned_as_text() -> None:
    response = parse_gemini_response(
        encode(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": "Internal thought",
                                    "thought": True,
                                },
                                {
                                    "text": "Visible response",
                                },
                            ],
                        },
                        "finishReason": "STOP",
                    }
                ]
            }
        ),
    )

    assert response.text == "Visible response"


def test_unsupported_function_call_is_rejected() -> None:
    with pytest.raises(ExecutionResponseError):
        parse_gemini_response(
            encode(
                {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "functionCall": {
                                            "name": "example",
                                        },
                                    },
                                ],
                            },
                            "finishReason": "STOP",
                        }
                    ]
                }
            ),
        )


def test_safety_response_discards_text() -> None:
    response = parse_gemini_response(
        example_response(
            finish_reason="SAFETY",
        ),
    )

    assert response.text == ""
    assert response.finish_reason == FinishReason.SAFETY


def test_prompt_block_is_mapped_to_safety() -> None:
    response = parse_gemini_response(
        encode(
            {
                "promptFeedback": {
                    "blockReason": "SAFETY",
                },
                "usageMetadata": {
                    "totalTokenCount": 20,
                },
            }
        ),
    )

    assert response.text == ""
    assert response.finish_reason == FinishReason.SAFETY
    assert response.usage is not None
    assert response.usage.total_tokens == 20


def test_empty_candidates_are_rejected() -> None:
    with pytest.raises(ExecutionResponseError):
        parse_gemini_response(
            b'{"candidates":[]}',
        )


def test_multiple_candidates_are_rejected() -> None:
    with pytest.raises(ExecutionResponseError):
        parse_gemini_response(
            encode(
                {
                    "candidates": [
                        {"finishReason": "STOP"},
                        {"finishReason": "STOP"},
                    ]
                }
            ),
        )


def test_invalid_json_is_rejected() -> None:
    with pytest.raises(ExecutionResponseError):
        parse_gemini_response(
            b"not valid json",
        )


def test_empty_completed_response_is_rejected() -> None:
    with pytest.raises(ExecutionResponseError):
        parse_gemini_response(
            encode(
                {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"text": ""},
                                ],
                            },
                            "finishReason": "STOP",
                        }
                    ]
                }
            ),
        )
