from vaguito.modules.ai.domain.token_estimation import RequestLimits
from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.infrastructure.turn_settings import (
    ConversationSettings,
    effective_context_limits,
    effective_output_limit,
)


def test_token_request_limits_cap_conversation_limits() -> None:
    conversation = ConversationSettings(
        conversation_max_messages=20,
        conversation_max_message_bytes=400,
        conversation_max_system_instruction_bytes=300,
        conversation_max_total_content_bytes=1000,
        conversation_max_output_tokens=128,
    )
    tokens = TokenEstimationSettings(
        ai_token_request_limits=RequestLimits(
            max_messages=5,
            max_message_bytes=100,
            max_system_instruction_bytes=80,
            max_total_content_bytes=250,
            max_output_tokens=32,
        )
    )
    bounds = effective_context_limits(conversation, tokens)
    assert bounds.max_messages == 5
    assert bounds.max_message_bytes == 100
    assert bounds.max_system_instruction_bytes == 80
    assert bounds.max_total_content_bytes == 250
    assert effective_output_limit(conversation, tokens) == 32


def test_lower_conversation_limits_are_preserved() -> None:
    conversation = ConversationSettings(
        conversation_max_messages=3,
        conversation_max_message_bytes=128,
        conversation_max_system_instruction_bytes=64,
        conversation_max_total_content_bytes=256,
        conversation_max_output_tokens=16,
    )
    tokens = TokenEstimationSettings()
    bounds = effective_context_limits(conversation, tokens)
    assert bounds.max_messages == 3
    assert bounds.max_message_bytes == 128
    assert bounds.max_system_instruction_bytes == 64
    assert bounds.max_total_content_bytes == 256
    assert effective_output_limit(conversation, tokens) == 16
