from typing import Annotated

from fastapi import APIRouter, Depends

from vaguito.core.config import Settings, get_settings
from vaguito.modules.health.schemas import HealthResponse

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
