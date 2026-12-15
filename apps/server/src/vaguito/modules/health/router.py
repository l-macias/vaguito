from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Response
from fastapi import status as http_status
from sqlalchemy.exc import SQLAlchemyError

from vaguito.core.config import Settings, get_settings
from vaguito.infrastructure.database.dependencies import (
    DatabaseDependency,
)
from vaguito.modules.health.schemas import (
    HealthResponse,
    ReadinessResponse,
)

router = APIRouter(
    prefix="/health",
    tags=["Health"],
)

SettingsDependency = Annotated[
    Settings,
    Depends(get_settings),
]


@router.get("", response_model=HealthResponse)
async def get_health(
    settings: SettingsDependency,
) -> HealthResponse:
    return HealthResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={
        503: {"model": ReadinessResponse},
    },
)
async def get_readiness(
    database: DatabaseDependency,
    response: Response,
) -> ReadinessResponse:
    try:
        await database.check_connection()

    except SQLAlchemyError:
        logger = structlog.get_logger(__name__)
        logger.warning("database_readiness_failed")

        response.status_code = http_status.HTTP_503_SERVICE_UNAVAILABLE

        return ReadinessResponse(
            status="not_ready",
            database="disconnected",
        )

    return ReadinessResponse(
        status="ready",
        database="connected",
    )
