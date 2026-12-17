from collections.abc import Callable
from datetime import datetime

from vaguito.core.config import Settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.infrastructure.fallback_composition import (
    build_operational_fallback_gateway,
)
from vaguito.modules.ai.infrastructure.fallback_settings import FallbackSettings
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import GeminiExecutionSettings
from vaguito.modules.ai.infrastructure.routing_settings import RoutingSettings
from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.application.context_builder import ContextBuilder
from vaguito.modules.conversation.application.turn_service import ConversationService, utc_now
from vaguito.modules.conversation.infrastructure.ai_generator import (
    AIConversationGenerator,
    RoutedGenerator,
)
from vaguito.modules.conversation.infrastructure.repository import SQLAlchemyConversationRepository
from vaguito.modules.conversation.infrastructure.turn_repository import SQLAlchemyTurnRepository
from vaguito.modules.conversation.infrastructure.turn_settings import (
    ConversationSettings,
    effective_context_limits,
    effective_output_limit,
)
from vaguito.modules.household.infrastructure.profile import PrivateProfile
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.infrastructure.repository import SQLAlchemyMemoryRepository


def build_conversation_service(
    database: Database,
    *,
    gateway: RoutedGenerator,
    conversation_settings: ConversationSettings,
    token_settings: TokenEstimationSettings,
    profile: PrivateProfile | None = None,
    clock: Callable[[], datetime] = utc_now,
) -> ConversationService:
    limits = effective_context_limits(conversation_settings, token_settings)
    conversations = SQLAlchemyConversationRepository(
        database, max_page_size=limits.max_messages, profile=profile
    )
    return ConversationService(
        conversations=conversations,
        turns=SQLAlchemyTurnRepository(database, profile=profile),
        check_access=profile.check if profile else None,
        context_builder=ContextBuilder(
            repository=conversations,
            limits=limits,
            memory=MemoryService(
                SQLAlchemyMemoryRepository(database, profile=profile), clock=clock
            ),
        ),
        generator=AIConversationGenerator(
            gateway, max_output_tokens=effective_output_limit(conversation_settings, token_settings)
        ),
        clock=clock,
    )


def build_operational_conversation_service(
    database: Database,
    *,
    settings: Settings,
    gemini_settings: GeminiExecutionSettings,
    token_settings: TokenEstimationSettings,
    routing_settings: RoutingSettings,
    fallback_settings: FallbackSettings,
    conversation_settings: ConversationSettings,
    timeout_seconds: float,
    profile: PrivateProfile | None = None,
) -> ConversationService:
    gateway = build_operational_fallback_gateway(
        database,
        settings=settings,
        gemini_settings=gemini_settings,
        token_settings=token_settings,
        routing_settings=routing_settings,
        fallback_settings=fallback_settings,
        timeout_seconds=timeout_seconds,
    )
    return build_conversation_service(
        database,
        gateway=gateway,
        profile=profile,
        conversation_settings=conversation_settings,
        token_settings=token_settings,
    )
