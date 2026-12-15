from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.exceptions import (
    CatalogIntegrityError,
)
from vaguito.modules.ai.domain.repositories import (
    ModelRepository,
    ProviderRepository,
    RouteRepository,
)
from vaguito.modules.ai.domain.unit_of_work import (
    CatalogUnitOfWork,
)
from vaguito.modules.ai.infrastructure.repositories.model import (
    SQLAlchemyModelRepository,
)
from vaguito.modules.ai.infrastructure.repositories.provider import (
    SQLAlchemyProviderRepository,
)
from vaguito.modules.ai.infrastructure.repositories.route import (
    SQLAlchemyRouteRepository,
)


class SQLAlchemyCatalogUnitOfWork:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

        self.providers: ProviderRepository = SQLAlchemyProviderRepository(session)

        self.models: ModelRepository = SQLAlchemyModelRepository(session)

        self.routes: RouteRepository = SQLAlchemyRouteRepository(session)

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()


@asynccontextmanager
async def catalog_unit_of_work(
    database: Database,
) -> AsyncGenerator[CatalogUnitOfWork, None]:
    async with database.session() as session:
        unit_of_work = SQLAlchemyCatalogUnitOfWork(session)

        try:
            yield unit_of_work

        except IntegrityError as exc:
            await session.rollback()

            raise CatalogIntegrityError("A catalog integrity constraint was violated.") from exc

        finally:
            if session.in_transaction():
                await session.rollback()
