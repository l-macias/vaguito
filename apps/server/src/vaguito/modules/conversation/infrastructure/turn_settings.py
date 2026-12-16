from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.domain.context_window import ContextLimits


class ConversationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="VAGUITO_",
        extra="ignore",
        case_sensitive=False,
    )

    conversation_max_messages: int = Field(default=21, ge=1, le=1024)
    conversation_max_message_bytes: int = Field(default=8192, ge=1, le=1_048_576)
    conversation_max_system_instruction_bytes: int = Field(default=4096, ge=1, le=1_048_576)
    conversation_max_total_content_bytes: int = Field(default=32768, ge=1, le=4_194_304)
    conversation_max_output_tokens: int = Field(default=512, ge=1, le=32768)


def effective_context_limits(
    conversation: ConversationSettings, tokens: TokenEstimationSettings
) -> ContextLimits:
    request = tokens.ai_token_request_limits
    return ContextLimits(
        max_messages=min(conversation.conversation_max_messages, request.max_messages),
        max_message_bytes=min(
            conversation.conversation_max_message_bytes, request.max_message_bytes
        ),
        max_system_instruction_bytes=min(
            conversation.conversation_max_system_instruction_bytes,
            request.max_system_instruction_bytes,
        ),
        max_total_content_bytes=min(
            conversation.conversation_max_total_content_bytes, request.max_total_content_bytes
        ),
    )


def effective_output_limit(
    conversation: ConversationSettings, tokens: TokenEstimationSettings
) -> int:
    return min(
        conversation.conversation_max_output_tokens,
        tokens.ai_token_request_limits.max_output_tokens,
    )
