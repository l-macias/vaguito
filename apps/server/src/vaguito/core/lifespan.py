from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI

from vaguito.core.config import get_settings
from vaguito.core.logging import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()

    configure_logging(settings)

    logger = structlog.get_logger(__name__)

    app.state.settings = settings

    logger.info(
        "application_starting",
        application=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )

    try:
        yield
    finally:
        logger.info("application_stopping")
