from enum import StrEnum


class ModelCapability(StrEnum):
    TEXT = "text"
    AUDIO_INPUT = "audio_input"
    AUDIO_OUTPUT = "audio_output"
    BIDIRECTIONAL_AUDIO = "bidirectional_audio"
    VISION = "vision"
    TOOL_CALLING = "tool_calling"
    STREAMING = "streaming"
    EMBEDDINGS = "embeddings"
    STRUCTURED_OUTPUT = "structured_output"


class RoutePurpose(StrEnum):
    CONVERSATION = "conversation"
    REASONING = "reasoning"
    VOICE = "voice"
    VISION = "vision"
    EMBEDDINGS = "embeddings"
    TRANSCRIPTION = "transcription"
    TOOL_SELECTION = "tool_selection"


class ModelSource(StrEnum):
    MANUAL = "manual"
    DISCOVERED = "discovered"
