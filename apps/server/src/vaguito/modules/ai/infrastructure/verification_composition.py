from vaguito.core.config import Settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.technical_verification import (
    TechnicalVerificationService,
)
from vaguito.modules.ai.infrastructure.execution_composition import (
    build_operational_inference_gateway,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import (
    GeminiExecutionSettings,
)
from vaguito.modules.ai.infrastructure.repositories.execution_targets import (
    SQLAlchemyExecutionTargetRepository,
)
from vaguito.modules.ai.infrastructure.repositories.technical_evidence import (
    SQLAlchemyTechnicalEvidenceRepository,
)
from vaguito.modules.ai.infrastructure.token_estimation_settings import (
    TokenEstimationSettings,
)


def build_technical_verification(
    database: Database,
    *,
    settings: Settings,
    gemini_settings: GeminiExecutionSettings,
    token_settings: TokenEstimationSettings,
    timeout_seconds: float,
) -> TechnicalVerificationService:
    gateway = build_operational_inference_gateway(
        database,
        settings=settings,
        gemini_settings=gemini_settings,
        token_settings=token_settings,
        timeout_seconds=timeout_seconds,
    )

    return TechnicalVerificationService(
        targets=SQLAlchemyExecutionTargetRepository(
            database,
        ),
        executor=gateway,
        evidence=SQLAlchemyTechnicalEvidenceRepository(
            database,
        ),
    )
