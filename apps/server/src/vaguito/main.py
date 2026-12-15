from fastapi import FastAPI

from vaguito.api.v1.router import api_router
from vaguito.core.config import get_settings
from vaguito.core.lifespan import lifespan


def create_app() -> FastAPI:
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=("Personal home intelligence and automation platform."),
        debug=settings.debug,
        lifespan=lifespan,
    )

    application.include_router(api_router)

    return application
