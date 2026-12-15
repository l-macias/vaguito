from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.modules.ai.domain.entities import Route
from vaguito.modules.ai.domain.exceptions import (
    CatalogNotFoundError,
    DomainValidationError,
)
from vaguito.modules.ai.infrastructure.mappers import (
    route_to_domain,
)
from vaguito.modules.ai.infrastructure.models import AIRoute


class SQLAlchemyRouteRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, route_id: UUID) -> Route | None:
        record = await self._session.get(
            AIRoute,
            route_id,
        )

        if record is None:
            return None

        return route_to_domain(record)

    async def list_by_purpose(
        self,
        purpose: str,
    ) -> list[Route]:
        statement = (
            select(AIRoute)
            .where(
                AIRoute.purpose == purpose,
            )
            .order_by(
                AIRoute.priority,
            )
        )

        result = await self._session.scalars(statement)

        return [route_to_domain(record) for record in result]

    async def add(self, route: Route) -> Route:
        record = AIRoute(
            id=route.id,
            purpose=route.purpose,
            model_id=route.model_id,
            priority=route.priority,
            enabled=route.enabled,
        )

        self._session.add(record)

        await self._session.flush()
        await self._session.refresh(record)

        return route_to_domain(record)

    async def update(self, route: Route) -> Route:
        record = await self._session.get(
            AIRoute,
            route.id,
        )

        if record is None:
            raise CatalogNotFoundError(f"Route {route.id} was not found.")

        if record.purpose != route.purpose or record.model_id != route.model_id:
            raise DomainValidationError("Route identity cannot be changed.")

        record.priority = route.priority
        record.enabled = route.enabled

        await self._session.flush()
        await self._session.refresh(record)

        return route_to_domain(record)
