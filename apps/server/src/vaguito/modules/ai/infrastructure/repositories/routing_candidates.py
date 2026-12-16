from sqlalchemy import select

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.routing import (
    RoutingCandidate,
    RoutingRequest,
)
from vaguito.modules.ai.infrastructure.models import (
    AIModel,
    AIProvider,
    AIRoute,
)


class RoutingCandidateLimitExceeded(RuntimeError):
    """Raised when discovery exceeds its configured candidate limit."""


def _validate_candidate_limit(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("max_candidates must be a positive integer.")

    return value


class SQLAlchemyRoutingCandidateSource:
    """Read-only discovery of configured model routing candidates."""

    def __init__(
        self,
        database: Database,
        *,
        max_candidates: int,
    ) -> None:
        self._database = database
        self._max_candidates = _validate_candidate_limit(max_candidates)

    async def discover(
        self,
        request: RoutingRequest,
    ) -> tuple[RoutingCandidate, ...]:
        statement = (
            select(
                AIRoute.id.label("route_id"),
                AIProvider.id.label("provider_id"),
                AIModel.id.label("model_id"),
                AIProvider.slug,
                AIModel.external_id,
                AIRoute.priority,
                AIProvider.catalog_revision,
            )
            .select_from(AIRoute)
            .join(
                AIModel,
                AIModel.id == AIRoute.model_id,
            )
            .join(
                AIProvider,
                AIProvider.id == AIModel.provider_id,
            )
            .where(
                AIRoute.purpose == request.purpose.value,
            )
            .order_by(
                AIRoute.priority.asc(),
                AIRoute.id.asc(),
            )
            .limit(self._max_candidates + 1)
        )

        async with self._database.session() as session:
            result = await session.execute(statement)
            rows = result.tuples().all()

        if len(rows) > self._max_candidates:
            raise RoutingCandidateLimitExceeded("Configured routing candidate limit exceeded.")

        return tuple(
            RoutingCandidate(
                route_id=route_id,
                provider_id=provider_id,
                model_id=model_id,
                provider_slug=provider_slug,
                external_id=external_id,
                priority=priority,
                catalog_revision=catalog_revision,
            )
            for (
                route_id,
                provider_id,
                model_id,
                provider_slug,
                external_id,
                priority,
                catalog_revision,
            ) in rows
        )
