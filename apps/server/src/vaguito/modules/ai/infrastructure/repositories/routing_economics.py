from collections.abc import Mapping
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, select

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.economic_eligibility import EconomicSnapshot
from vaguito.modules.ai.domain.economics import EconomicOperation, EconomicPolicy, QuotaConsumption
from vaguito.modules.ai.domain.routing import RoutingCandidate, RoutingContractError
from vaguito.modules.ai.infrastructure.mappers import normalize_optional_datetime
from vaguito.modules.ai.infrastructure.models import AIModel, AIProvider, AIRoute
from vaguito.modules.ai.infrastructure.models.economics import (
    AIEconomicLock,
    AIEconomicPolicy,
    AIQuotaGroup,
    AIUsageReservation,
)
from vaguito.modules.ai.infrastructure.repositories.economic_queries import (
    consumption_columns,
    consumption_filters,
    stale_dispatch_filters,
)
from vaguito.modules.ai.infrastructure.repositories.economics import (
    group_to_domain,
    policy_to_domain,
)


def _validate_limit(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("max_candidates must be a positive integer.")
    return value


def _optional_policy(record: AIEconomicPolicy | None) -> EconomicPolicy | None:
    return policy_to_domain(record) if record is not None else None


class SQLAlchemyRoutingEconomicRepository:
    def __init__(self, database: Database, *, max_candidates: int) -> None:
        self._database = database
        self._max_candidates = _validate_limit(max_candidates)

    async def load_many(
        self, candidates: tuple[RoutingCandidate, ...], evaluated_at: datetime
    ) -> Mapping[UUID, EconomicSnapshot]:
        if len(candidates) > self._max_candidates:
            raise RoutingContractError("Routing economic candidate limit exceeded.")
        if not candidates:
            return {}
        if evaluated_at.tzinfo is None or evaluated_at.utcoffset() is None:
            raise RoutingContractError("Economic evaluation requires a timezone-aware clock.")
        now = evaluated_at.astimezone(UTC)
        route_ids = tuple(item.route_id for item in candidates)
        if len(set(route_ids)) != len(route_ids):
            raise RoutingContractError("Duplicate candidate route identifiers.")
        # Restrict aggregate scans to groups associated with requested routes.
        group_ids = (
            select(AIEconomicPolicy.group_id)
            .join(AIRoute, AIRoute.model_id == AIEconomicPolicy.model_id)
            .where(
                AIRoute.id.in_(route_ids),
                AIEconomicPolicy.operation == EconomicOperation.GENERATE_CONTENT.value,
            )
        )
        usage = (
            select(AIUsageReservation.group_id, *consumption_columns(now))
            .where(AIUsageReservation.group_id.in_(group_ids), *consumption_filters(now))
            .group_by(AIUsageReservation.group_id)
            .subquery()
        )
        stale = (
            select(AIUsageReservation.group_id)
            .where(AIUsageReservation.group_id.in_(group_ids), *stale_dispatch_filters(now))
            .distinct()
            .subquery()
        )
        statement = (
            select(
                AIRoute,
                AIModel.id,
                AIModel.external_id,
                AIModel.enabled,
                AIModel.available,
                AIProvider.id,
                AIProvider.slug,
                AIProvider.enabled,
                AIProvider.catalog_revision,
                AIEconomicPolicy,
                AIQuotaGroup,
                AIEconomicLock,
                usage.c.minute_requests,
                usage.c.minute_tokens,
                usage.c.daily_requests,
                stale.c.group_id,
            )
            .select_from(AIRoute)
            .join(AIModel, AIModel.id == AIRoute.model_id)
            .join(AIProvider, AIProvider.id == AIModel.provider_id)
            .outerjoin(
                AIEconomicPolicy,
                and_(
                    AIEconomicPolicy.model_id == AIModel.id,
                    AIEconomicPolicy.operation == EconomicOperation.GENERATE_CONTENT.value,
                ),
            )
            .outerjoin(AIQuotaGroup, AIQuotaGroup.id == AIEconomicPolicy.group_id)
            .outerjoin(AIEconomicLock, AIEconomicLock.id == 1)
            .outerjoin(usage, usage.c.group_id == AIQuotaGroup.id)
            .outerjoin(stale, stale.c.group_id == AIQuotaGroup.id)
            .where(AIRoute.id.in_(route_ids))
        )
        async with self._database.session() as session:
            result = await session.execute(statement)
            snapshots: dict[UUID, EconomicSnapshot] = {}
            for (
                route,
                model_id,
                external_id,
                model_enabled,
                model_available,
                provider_id,
                slug,
                provider_enabled,
                revision,
                policy,
                group,
                lock,
                rpm,
                tpm,
                rpd,
                stale_group,
            ) in result.tuples():
                snapshots[route.id] = EconomicSnapshot(
                    candidate=RoutingCandidate(
                        route_id=route.id,
                        provider_id=provider_id,
                        model_id=model_id,
                        provider_slug=slug,
                        external_id=external_id,
                        priority=route.priority,
                        catalog_revision=revision,
                    ),
                    route_enabled=route.enabled,
                    purpose=route.purpose,
                    provider_enabled=provider_enabled,
                    model_enabled=model_enabled,
                    model_available=model_available,
                    policy=_optional_policy(policy),
                    group=group_to_domain(group) if group is not None else None,
                    consumption=QuotaConsumption(
                        minute_requests=int(rpm or 0),
                        minute_tokens=int(tpm or 0),
                        daily_requests=int(rpd or 0),
                    ),
                    stale_dispatch=stale_group is not None,
                    coordination_available=lock is not None,
                    last_economic_at=normalize_optional_datetime(lock.last_at)
                    if lock is not None
                    else None,
                )
            return snapshots
