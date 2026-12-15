from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
)
from vaguito.modules.ai.application.inference_gateway import (
    InferenceGateway,
)
from vaguito.modules.ai.domain.inference import TokenEstimator
from vaguito.modules.ai.infrastructure.composition import (
    build_capability_governance,
    build_economic_governance,
)
from vaguito.modules.ai.infrastructure.repositories.execution_targets import (
    SQLAlchemyExecutionTargetRepository,
)


def build_inference_gateway(
    database: Database,
    *,
    registry: ExecutionRegistry,
    estimator: TokenEstimator,
    timeout_seconds: float,
) -> InferenceGateway:
    return InferenceGateway(
        targets=SQLAlchemyExecutionTargetRepository(
            database,
        ),
        capabilities=build_capability_governance(
            database,
        ),
        economics=build_economic_governance(
            database,
        ),
        registry=registry,
        estimator=estimator,
        timeout_seconds=timeout_seconds,
    )
