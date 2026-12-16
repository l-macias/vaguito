from collections.abc import Mapping
from uuid import UUID

from sqlalchemy import and_, func, select

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.capabilities import CapabilityEvidence
from vaguito.modules.ai.domain.inference import ExecutionTarget
from vaguito.modules.ai.domain.routing import RoutingCandidate, RoutingContractError
from vaguito.modules.ai.domain.technical_eligibility import RoutingSnapshot
from vaguito.modules.ai.infrastructure.mappers import (
    model_to_domain,
    provider_to_domain,
    route_to_domain,
)
from vaguito.modules.ai.infrastructure.models import AIModel, AIProvider, AIRoute
from vaguito.modules.ai.infrastructure.models.capability_evidence import AICapabilityEvidence
from vaguito.modules.ai.infrastructure.repositories.capabilities import evidence_to_domain


def _validate_limit(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("max_candidates must be a positive integer.")
    return value


def _map_optional_evidence(record: AICapabilityEvidence | None) -> CapabilityEvidence | None:
    return evidence_to_domain(record) if record is not None else None


class SQLAlchemyRoutingSnapshotRepository:
    """Load routes, targets and latest evidence in one bounded SQL statement."""

    def __init__(self, database: Database, *, max_candidates: int) -> None:
        self._database = database
        self._max_candidates = _validate_limit(max_candidates)

    async def load_many(
        self,
        candidates: tuple[RoutingCandidate, ...],
    ) -> Mapping[UUID, RoutingSnapshot]:
        if len(candidates) > self._max_candidates:
            raise RoutingContractError("Routing snapshot candidate limit exceeded.")
        if not candidates:
            return {}

        route_ids = tuple(candidate.route_id for candidate in candidates)
        if len(set(route_ids)) != len(route_ids):
            raise RoutingContractError("Duplicate candidate route identifiers.")

        # Filter the aggregate to the candidate models, avoiding a full evidence history load.
        model_ids = tuple(dict.fromkeys(candidate.model_id for candidate in candidates))
        latest = (
            select(
                AICapabilityEvidence.model_id,
                AICapabilityEvidence.capability,
                func.max(AICapabilityEvidence.revision).label("revision"),
            )
            .where(AICapabilityEvidence.model_id.in_(model_ids))
            .group_by(AICapabilityEvidence.model_id, AICapabilityEvidence.capability)
            .subquery()
        )
        statement = (
            select(AIRoute, AIModel, AIProvider, AICapabilityEvidence)
            .select_from(AIRoute)
            .join(AIModel, AIModel.id == AIRoute.model_id)
            .join(AIProvider, AIProvider.id == AIModel.provider_id)
            .outerjoin(latest, latest.c.model_id == AIModel.id)
            .outerjoin(
                AICapabilityEvidence,
                and_(
                    AICapabilityEvidence.model_id == latest.c.model_id,
                    AICapabilityEvidence.capability == latest.c.capability,
                    AICapabilityEvidence.revision == latest.c.revision,
                ),
            )
            .where(AIRoute.id.in_(route_ids))
            .order_by(AIRoute.id, AICapabilityEvidence.capability)
        )

        async with self._database.session() as session:
            result = await session.execute(statement)
            snapshots: dict[UUID, RoutingSnapshot] = {}
            evidence_by_route: dict[UUID, list[CapabilityEvidence]] = {}

            for route, model, provider, evidence_record in result.tuples():
                route_id = route.id
                if route_id not in snapshots:
                    snapshots[route_id] = RoutingSnapshot(
                        route=route_to_domain(route),
                        target=ExecutionTarget(
                            provider=provider_to_domain(provider),
                            model=model_to_domain(model),
                            catalog_revision=provider.catalog_revision,
                        ),
                        evidence=(),
                    )
                    evidence_by_route[route_id] = []

                evidence = _map_optional_evidence(evidence_record)
                if evidence is not None:
                    evidence_by_route[route_id].append(evidence)

            return {
                route_id: RoutingSnapshot(
                    route=snapshot.route,
                    target=snapshot.target,
                    evidence=tuple(evidence_by_route[route_id]),
                )
                for route_id, snapshot in snapshots.items()
            }
