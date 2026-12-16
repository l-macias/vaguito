from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.modules.ai.domain.authorized_execution import (
    AuthorizedExecution,
    DuplicateExecutionError,
)
from vaguito.modules.ai.domain.capabilities import (
    CapabilityStatus,
    evaluate_evidence,
)
from vaguito.modules.ai.domain.economics import (
    EconomicOperation,
    EconomicPolicyDenied,
    ExecutionMode,
    ReservationConflict,
    ReservationStatus,
    UsageReservation,
    ensure_quota_available,
)
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionAuthorizationError,
    ExecutionConfigurationError,
)
from vaguito.modules.ai.infrastructure.mappers import (
    model_to_domain,
    normalize_datetime,
    provider_to_domain,
)
from vaguito.modules.ai.infrastructure.models import (
    AIModel,
    AIProvider,
    AIRoute,
)
from vaguito.modules.ai.infrastructure.models.capability_evidence import (
    AICapabilityEvidence,
)
from vaguito.modules.ai.infrastructure.models.economics import (
    AIEconomicPolicy,
    AIQuotaGroup,
    AIUsageReservation,
)
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    evidence_to_domain,
)
from vaguito.modules.ai.infrastructure.repositories.economics import (
    MINUTE_WINDOW,
    SQLAlchemyEconomicRepository,
    group_to_domain,
    reservation_to_domain,
)


class SQLAlchemyAuthorizedExecutionRepository(
    SQLAlchemyEconomicRepository,
):
    def _ensure_supported_database(
        self,
        session: AsyncSession,
    ) -> None:
        dialect = session.get_bind().dialect.name

        if dialect != "sqlite":
            raise ExecutionConfigurationError(
                "Atomic execution authorization currently requires SQLite."
            )

    async def _resolve_authorized_target(
        self,
        session: AsyncSession,
        execution: AuthorizedExecution,
    ) -> tuple[AIProvider, AIModel]:
        target = execution.target

        provider = await session.get(
            AIProvider,
            target.provider.id,
        )

        model = await session.get(
            AIModel,
            target.model.id,
        )

        if provider is None or model is None:
            raise ExecutionAuthorizationError("Execution target is no longer available.")

        if model.provider_id != provider.id:
            raise ExecutionAuthorizationError("Execution target ownership is inconsistent.")

        if provider.catalog_revision != target.catalog_revision:
            raise ExecutionAuthorizationError("Catalog revision changed before authorization.")

        if provider_to_domain(provider) != target.provider:
            raise ExecutionAuthorizationError("Provider configuration changed.")

        if model_to_domain(model) != target.model:
            raise ExecutionAuthorizationError("Model configuration changed.")

        return provider, model

    async def _ensure_routing_authorization(
        self,
        session: AsyncSession,
        execution: AuthorizedExecution,
        model: AIModel,
    ) -> None:
        routing = execution.routing
        if routing is None:
            return
        routing.validate_target(execution.target)
        candidate = routing.candidate
        route = await session.get(AIRoute, candidate.route_id)
        if (
            route is None
            or not route.enabled
            or route.model_id != model.id
            or route.purpose != routing.purpose.value
            or route.priority != candidate.priority
        ):
            raise ExecutionAuthorizationError("Selected route changed before authorization.")
        if not {"generateContent", EconomicOperation.GENERATE_CONTENT.value}.intersection(
            model.supported_operations
        ):
            raise ExecutionAuthorizationError("Selected model no longer supports text generation.")

    async def _ensure_technical_authorization(
        self,
        session: AsyncSession,
        model: AIModel,
        mode: ExecutionMode,
        now: datetime,
        required_capabilities: frozenset[ModelCapability] = frozenset({ModelCapability.TEXT}),
    ) -> None:
        if mode == ExecutionMode.PROBE:
            return

        for capability in sorted(required_capabilities, key=lambda item: item.value):
            statement = (
                select(AICapabilityEvidence)
                .where(
                    AICapabilityEvidence.model_id == model.id,
                    AICapabilityEvidence.capability == capability.value,
                )
                .order_by(AICapabilityEvidence.revision.desc())
                .limit(1)
            )
            record = await session.scalar(statement)
            evidence = evidence_to_domain(record) if record is not None else None
            if evaluate_evidence(evidence, now) != CapabilityStatus.VERIFIED:
                if capability == ModelCapability.TEXT:
                    raise ExecutionAuthorizationError("Text capability is not currently verified.")
                raise ExecutionAuthorizationError("Required capability is not currently verified.")

    async def reserve_authorized(
        self,
        execution: AuthorizedExecution,
    ) -> UsageReservation:
        async with self._transaction() as transaction:
            session, _, now = transaction

            self._ensure_supported_database(
                session,
            )

            existing = await session.get(
                AIUsageReservation,
                execution.request_id,
            )

            if existing is not None:
                raise DuplicateExecutionError("Execution identifier has already been used.")

            provider, model = await self._resolve_authorized_target(
                session,
                execution,
            )

            request = execution.usage

            policy = await self._find_policy(
                session,
                model.id,
                request.operation,
            )

            if policy is None:
                raise EconomicPolicyDenied("No economic policy exists for this operation.")

            group = await session.get(
                AIQuotaGroup,
                policy.group_id,
            )

            if group is None:
                raise EconomicPolicyDenied("Quota group is unavailable.")

            self._ensure_execution(
                provider,
                model,
                policy,
                group,
                request.mode,
                now,
            )

            await self._ensure_routing_authorization(session, execution, model)
            await self._ensure_technical_authorization(
                session,
                model,
                request.mode,
                now,
                required_capabilities=(
                    execution.routing.required_capabilities
                    if execution.routing is not None
                    else frozenset({ModelCapability.TEXT})
                ),
            )

            await self._ensure_group_ready(
                session,
                group,
                now,
            )

            consumption = await self._consumption(
                session,
                group.id,
                now,
            )

            ensure_quota_available(
                group_to_domain(group).limits,
                consumption,
                request.estimated_tokens,
            )

            record = AIUsageReservation(
                id=execution.request_id,
                model_id=model.id,
                group_id=group.id,
                policy_id=policy.id,
                policy_revision=policy.revision,
                group_revision=group.revision,
                operation=request.operation.value,
                mode=request.mode.value,
                status=ReservationStatus.RESERVED.value,
                reserved_tokens=request.estimated_tokens,
                accounted_tokens=request.estimated_tokens,
                created_at=now,
                accounted_at=now,
            )

            session.add(record)

            await session.flush()

            return reservation_to_domain(record)

    async def dispatch_authorized(
        self,
        execution: AuthorizedExecution,
    ) -> UsageReservation:
        async with self._transaction() as transaction:
            session, _, now = transaction

            self._ensure_supported_database(
                session,
            )

            record = await self._reservation(
                session,
                execution.request_id,
            )

            if record.status != ReservationStatus.RESERVED.value:
                raise ReservationConflict("Only reserved operations can be dispatched.")

            if normalize_datetime(record.created_at) <= (now - MINUTE_WINDOW):
                raise ReservationConflict("Reservation expired before dispatch.")

            request = execution.usage

            if (
                record.model_id != execution.target.model.id
                or record.mode != request.mode.value
                or record.operation != request.operation.value
                or record.reserved_tokens != request.estimated_tokens
            ):
                raise ReservationConflict("Execution does not match its reservation.")

            provider, model = await self._resolve_authorized_target(
                session,
                execution,
            )

            policy = await session.get(
                AIEconomicPolicy,
                record.policy_id,
            )

            group = await session.get(
                AIQuotaGroup,
                record.group_id,
            )

            if policy is None or group is None:
                raise EconomicPolicyDenied("Reservation dependencies are unavailable.")

            if (
                policy.revision != record.policy_revision
                or group.revision != record.group_revision
                or policy.operation != record.operation
            ):
                raise ReservationConflict("Economic configuration changed after reservation.")

            self._ensure_execution(
                provider,
                model,
                policy,
                group,
                request.mode,
                now,
            )

            await self._ensure_routing_authorization(session, execution, model)
            await self._ensure_technical_authorization(
                session,
                model,
                request.mode,
                now,
                required_capabilities=(
                    execution.routing.required_capabilities
                    if execution.routing is not None
                    else frozenset({ModelCapability.TEXT})
                ),
            )

            await self._ensure_group_ready(
                session,
                group,
                now,
            )

            consumption = await self._consumption(
                session,
                group.id,
                now,
                exclude_id=record.id,
            )

            ensure_quota_available(
                group_to_domain(group).limits,
                consumption,
                record.reserved_tokens,
            )

            record.status = ReservationStatus.DISPATCHED.value
            record.dispatched_at = now
            record.accounted_at = now

            await session.flush()

            return reservation_to_domain(record)
