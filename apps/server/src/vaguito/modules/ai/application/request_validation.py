from vaguito.modules.ai.domain.exceptions import DomainValidationError
from vaguito.modules.ai.domain.inference import TextGenerationRequest
from vaguito.modules.ai.domain.token_estimation import (
    RequestLimitExceeded,
    RequestLimits,
    RequestMetrics,
)


def bounded_utf8_size(
    content: str,
    limit: int,
    field_name: str,
) -> int:
    # Every valid Unicode code point requires at least
    # one UTF-8 byte. Reject oversized strings before
    # allocating their encoded representation.
    if len(content) > limit:
        raise RequestLimitExceeded(f"{field_name} exceeds its byte limit.")

    try:
        size = len(
            content.encode("utf-8"),
        )

    except UnicodeEncodeError:
        raise DomainValidationError(f"{field_name} contains invalid Unicode.") from None

    if size > limit:
        raise RequestLimitExceeded(f"{field_name} exceeds its byte limit.")

    return size


class RequestValidator:
    def __init__(
        self,
        limits: RequestLimits,
    ) -> None:
        self._limits = limits

    def validate(
        self,
        request: TextGenerationRequest,
    ) -> RequestMetrics:
        limits = self._limits

        message_count = len(
            request.messages,
        )

        if message_count > limits.max_messages:
            raise RequestLimitExceeded("Request exceeds its message count limit.")

        if request.max_output_tokens > limits.max_output_tokens:
            raise RequestLimitExceeded("Request exceeds its output token limit.")

        instruction = request.system_instruction

        system_bytes = (
            bounded_utf8_size(
                instruction,
                limits.max_system_instruction_bytes,
                "System instruction",
            )
            if instruction is not None
            else 0
        )

        message_bytes = 0

        remaining = limits.max_total_content_bytes - system_bytes

        for message in request.messages:
            allowed = min(
                limits.max_message_bytes,
                remaining,
            )

            size = bounded_utf8_size(
                message.content,
                allowed,
                "Message content",
            )

            message_bytes += size
            remaining -= size

        return RequestMetrics(
            message_count=message_count,
            message_bytes=message_bytes,
            system_instruction_bytes=system_bytes,
            has_system_instruction=instruction is not None,
        )
