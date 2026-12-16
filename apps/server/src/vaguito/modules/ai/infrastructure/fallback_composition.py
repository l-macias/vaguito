from collections.abc import Callable
from datetime import datetime

from vaguito.core.config import Settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.capability_governance import CapabilityGovernanceService
from vaguito.modules.ai.application.execution_registry import ExecutionRegistry
from vaguito.modules.ai.application.fallback_engine import FallbackEngine
from vaguito.modules.ai.application.inference_gateway import InferenceGateway
from vaguito.modules.ai.application.model_router import utc_now
from vaguito.modules.ai.domain.fallback import FallbackPolicy
from vaguito.modules.ai.domain.inference import TokenEstimator
from vaguito.modules.ai.domain.ranking import RankingStrategy
from vaguito.modules.ai.infrastructure.execution_composition import build_gemini_execution_registry
from vaguito.modules.ai.infrastructure.fallback_settings import FallbackSettings
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import GeminiExecutionSettings
from vaguito.modules.ai.infrastructure.repositories.authorized_execution import (
    SQLAlchemyAuthorizedExecutionRepository,
)
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    SQLAlchemyCapabilityRepository,
)
from vaguito.modules.ai.infrastructure.repositories.execution_targets import (
    SQLAlchemyExecutionTargetRepository,
)
from vaguito.modules.ai.infrastructure.routing_composition import build_model_router
from vaguito.modules.ai.infrastructure.routing_settings import RoutingSettings
from vaguito.modules.ai.infrastructure.token_estimation_settings import (
    TokenEstimationSettings,
    build_token_estimator,
)


def build_fallback_gateway(
    database: Database,
    *,
    registry: ExecutionRegistry,
    estimator: TokenEstimator,
    settings: RoutingSettings,
    fallback_settings: FallbackSettings,
    timeout_seconds: float,
    ranking: RankingStrategy | None = None,
    clock: Callable[[], datetime] = utc_now,
) -> FallbackEngine:
    router = build_model_router(
        database,
        registry=registry,
        estimator=estimator,
        settings=settings,
        ranking=ranking,
        clock=clock,
    )
    executor = InferenceGateway(
        targets=SQLAlchemyExecutionTargetRepository(database),
        capabilities=CapabilityGovernanceService(
            SQLAlchemyCapabilityRepository(database), clock=clock
        ),
        execution_repository=SQLAlchemyAuthorizedExecutionRepository(database, clock=clock),
        registry=registry,
        estimator=estimator,
        timeout_seconds=timeout_seconds,
    )
    return FallbackEngine(
        router=router,
        executor=executor,
        policy=FallbackPolicy(max_attempts=fallback_settings.ai_fallback_max_attempts),
    )


def build_operational_fallback_gateway(
    database: Database,
    *,
    settings: Settings,
    gemini_settings: GeminiExecutionSettings,
    token_settings: TokenEstimationSettings,
    routing_settings: RoutingSettings,
    fallback_settings: FallbackSettings,
    timeout_seconds: float,
) -> FallbackEngine:
    return build_fallback_gateway(
        database,
        registry=build_gemini_execution_registry(settings, gemini_settings, token_settings),
        estimator=build_token_estimator(token_settings),
        settings=routing_settings,
        fallback_settings=fallback_settings,
        timeout_seconds=timeout_seconds,
    )
