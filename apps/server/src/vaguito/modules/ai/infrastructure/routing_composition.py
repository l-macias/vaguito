from collections.abc import Callable
from datetime import datetime

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.candidate_eligibility import CandidateEligibilityService
from vaguito.modules.ai.application.economic_eligibility import EconomicEligibilityService
from vaguito.modules.ai.application.execution_registry import ExecutionRegistry
from vaguito.modules.ai.application.model_router import DynamicModelRouter, utc_now
from vaguito.modules.ai.application.ranking import PriorityRankingStrategy
from vaguito.modules.ai.application.technical_eligibility import TechnicalEligibilityService
from vaguito.modules.ai.domain.inference import TokenEstimator
from vaguito.modules.ai.domain.ranking import RankingStrategy
from vaguito.modules.ai.domain.routing import ModelRouter
from vaguito.modules.ai.infrastructure.repositories.routing_candidates import (
    SQLAlchemyRoutingCandidateSource,
)
from vaguito.modules.ai.infrastructure.repositories.routing_economics import (
    SQLAlchemyRoutingEconomicRepository,
)
from vaguito.modules.ai.infrastructure.repositories.routing_snapshots import (
    SQLAlchemyRoutingSnapshotRepository,
)
from vaguito.modules.ai.infrastructure.routing_settings import RoutingSettings


def build_model_router(
    database: Database,
    *,
    registry: ExecutionRegistry,
    estimator: TokenEstimator,
    settings: RoutingSettings,
    ranking: RankingStrategy | None = None,
    clock: Callable[[], datetime] = utc_now,
) -> ModelRouter:
    limit = settings.ai_routing_max_candidates
    return DynamicModelRouter(
        candidates=SQLAlchemyRoutingCandidateSource(database, max_candidates=limit),
        eligibility=CandidateEligibilityService(
            technical=TechnicalEligibilityService(
                snapshots=SQLAlchemyRoutingSnapshotRepository(database, max_candidates=limit),
                registry=registry,
                estimator=estimator,
                clock=clock,
            ),
            economic=EconomicEligibilityService(
                reader=SQLAlchemyRoutingEconomicRepository(database, max_candidates=limit),
                clock=clock,
            ),
        ),
        ranking=ranking if ranking is not None else PriorityRankingStrategy(),
        clock=clock,
    )
