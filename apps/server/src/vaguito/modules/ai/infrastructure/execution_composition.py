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
)
from vaguito.modules.ai.infrastructure.repositories.authorized_execution import (
    SQLAlchemyAuthorizedExecutionRepository,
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
        execution_repository=(
            SQLAlchemyAuthorizedExecutionRepository(
                database,
            )
        ),
        registry=registry,
        estimator=estimator,
        timeout_seconds=timeout_seconds,
    )
