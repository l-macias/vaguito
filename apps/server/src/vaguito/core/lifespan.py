from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI

from vaguito.core.config import get_settings
from vaguito.core.logging import configure_logging
from vaguito.infrastructure.database.engine import Database


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()

    configure_logging(settings)

    logger = structlog.get_logger(__name__)
    database = Database(settings.database_url)

    app.state.settings = settings
    app.state.database = database

    logger.info(
        "application_starting",
        application=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )

    try:
        await database.check_connection()

        logger.info("database_connected")

        yield

    finally:
        await database.close()

        logger.info("database_disconnected")
        logger.info("application_stopping")
