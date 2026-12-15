from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import case, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.catalog_sync import utc_now
from vaguito.modules.ai.domain.administration import AuditAction
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    EconomicPolicy,
    EconomicPolicyDenied,
    ExecutionMode,
    PolicyDecision,
    QuotaConsumption,
    QuotaGroup,
    QuotaLimits,
    ReservationConflict,
    ReservationStatus,
    UsageRequest,
    UsageReservation,
    ensure_policy_allows,
    ensure_quota_available,
)
from vaguito.modules.ai.domain.exceptions import (
    CatalogIntegrityError,
    CatalogNotFoundError,
    DomainValidationError,
)
from vaguito.modules.ai.domain.validation import (
    validate_aware_datetime,
    validate_text,
)
from vaguito.modules.ai.infrastructure.mappers import (
    normalize_datetime,
    normalize_optional_datetime,
)
from vaguito.modules.ai.infrastructure.models import (
    AIModel,
    AIProvider,
)
from vaguito.modules.ai.infrastructure.models.audit import AICatalogAudit
from vaguito.modules.ai.infrastructure.models.economics import (
    AIEconomicLock,
    AIEconomicPolicy,
    AIQuotaGroup,
    AIUsageReservation,
)

MINUTE_WINDOW = timedelta(minutes=1)
DAILY_WINDOW = timedelta(hours=24)


def group_to_domain(record: AIQuotaGroup) -> QuotaGroup:
    return QuotaGroup(
        id=record.id,
        provider_id=record.provider_id,
        slug=record.slug,
        blocked=record.blocked,
        revision=record.revision,
        limits=QuotaLimits(
            rpm=record.rpm,
            tpm=record.tpm,
            rpd=record.rpd,
        ),
    )


def policy_to_domain(record: AIEconomicPolicy) -> EconomicPolicy:
    return EconomicPolicy(
        id=record.id,
        model_id=record.model_id,
        group_id=record.group_id,
        operation=EconomicOperation(record.operation),
        revision=record.revision,
        decision=PolicyDecision(
            classification=EconomicClassification(
                record.classification,
            ),
            reference=record.reference,
            expires_at=normalize_datetime(
                record.expires_at,
            ),
            allow_inference=record.allow_inference,
            allow_probe=record.allow_probe,
        ),
    )


def reservation_to_domain(
    record: AIUsageReservation,
) -> UsageReservation:
    return UsageReservation(
        id=record.id,
        model_id=record.model_id,
        group_id=record.group_id,
        policy_id=record.policy_id,
        policy_revision=record.policy_revision,
        group_revision=record.group_revision,
        mode=ExecutionMode(record.mode),
        operation=EconomicOperation(record.operation),
        status=ReservationStatus(record.status),
        reserved_tokens=record.reserved_tokens,
        accounted_tokens=record.accounted_tokens,
        actual_tokens=record.actual_tokens,
        created_at=normalize_datetime(record.created_at),
        accounted_at=normalize_datetime(record.accounted_at),
        dispatched_at=normalize_optional_datetime(
            record.dispatched_at,
        ),
        finalized_at=normalize_optional_datetime(
            record.finalized_at,
        ),
    )


class SQLAlchemyEconomicRepository:
    def __init__(
        self,
        database: Database,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._database = database
        self._clock = clock

    @asynccontextmanager
    async def _transaction(
        self,
    ) -> AsyncGenerator[tuple[AsyncSession, int, datetime], None]:
        try:
            async with self._database.session() as session, session.begin():
                statement = (
                    update(AIEconomicLock)
                    .where(AIEconomicLock.id == 1)
                    .values(
                        revision=AIEconomicLock.revision + 1,
                    )
                    .returning(AIEconomicLock)
                )

                result = await session.execute(statement)
                lock = result.scalar_one_or_none()

                if lock is None:
                    raise EconomicPolicyDenied("Economic coordination is unavailable.")

                now = self._clock()
                validate_aware_datetime(now, "now")
                now = now.astimezone(UTC)

                previous = normalize_optional_datetime(
                    lock.last_at,
                )

                if previous is not None and now < previous:
                    raise EconomicPolicyDenied("System clock moved backwards.")

                lock.last_at = now

                yield session, lock.revision, now

        except IntegrityError:
            raise CatalogIntegrityError(
                "Economic operation violated an integrity constraint."
            ) from None

    async def _provider(
        self,
        session: AsyncSession,
        slug: str,
    ) -> AIProvider:
        statement = select(AIProvider).where(
            AIProvider.slug == slug,
        )

        result = await session.execute(statement)
        provider = result.scalar_one_or_none()

        if provider is None:
            raise CatalogNotFoundError("Economic provider was not found.")

        return provider

    async def _model(
        self,
        session: AsyncSession,
        provider_id: UUID,
        external_id: str,
    ) -> AIModel:
        statement = select(AIModel).where(
            AIModel.provider_id == provider_id,
            AIModel.external_id == external_id,
        )

        result = await session.execute(statement)
        model = result.scalar_one_or_none()

        if model is None:
            raise CatalogNotFoundError("Economic model was not found.")

        return model

    async def _find_group(
        self,
        session: AsyncSession,
        provider_id: UUID,
        slug: str,
    ) -> AIQuotaGroup | None:
        statement = select(AIQuotaGroup).where(
            AIQuotaGroup.provider_id == provider_id,
            AIQuotaGroup.slug == slug,
        )

        result = await session.execute(statement)

        return result.scalar_one_or_none()

    async def _find_policy(
        self,
        session: AsyncSession,
        model_id: UUID,
        operation: EconomicOperation,
    ) -> AIEconomicPolicy | None:
        statement = select(AIEconomicPolicy).where(
            AIEconomicPolicy.model_id == model_id,
            AIEconomicPolicy.operation == operation.value,
        )

        result = await session.execute(statement)

        return result.scalar_one_or_none()

    async def _reservation(
        self,
        session: AsyncSession,
        reservation_id: UUID,
    ) -> AIUsageReservation:
        record = await session.get(
            AIUsageReservation,
            reservation_id,
        )

        if record is None:
            raise CatalogNotFoundError("Usage reservation was not found.")

        return record

    def _audit(
        self,
        session: AsyncSession,
        provider: AIProvider,
        action: AuditAction,
        details: dict[str, object],
        model_id: UUID | None = None,
    ) -> None:
        provider.catalog_revision += 1

        session.add(
            AICatalogAudit(
                provider_id=provider.id,
                model_id=model_id,
                action=action.value,
                revision=provider.catalog_revision,
                details=details,
            )
        )

    async def configure_group(
        self,
        provider_slug: str,
        group_slug: str,
        limits: QuotaLimits,
        acknowledge_block: bool,
    ) -> QuotaGroup:
        validate_text(group_slug, "group_slug", 64)

        async with self._transaction() as transaction:
            session, revision, _ = transaction

            provider = await self._provider(
                session,
                provider_slug,
            )

            group = await self._find_group(
                session,
                provider.id,
                group_slug,
            )

            previous: dict[str, object] | None = None

            if group is None:
                group = AIQuotaGroup(
                    provider_id=provider.id,
                    slug=group_slug,
                    blocked=False,
                )

                session.add(group)

            else:
                previous = {
                    "rpm": group.rpm,
                    "tpm": group.tpm,
                    "rpd": group.rpd,
                    "blocked": group.blocked,
                }

            group.rpm = limits.rpm
            group.tpm = limits.tpm
            group.rpd = limits.rpd
            group.revision = revision

            if acknowledge_block:
                group.blocked = False

            await session.flush()

            self._audit(
                session,
                provider,
                AuditAction.QUOTA_GROUP_CONFIGURED,
                {
                    "group_id": str(group.id),
                    "slug": group.slug,
                    "previous": previous,
                    "rpm": group.rpm,
                    "tpm": group.tpm,
                    "rpd": group.rpd,
                    "blocked": group.blocked,
                    "block_acknowledged": acknowledge_block,
                },
            )

            return group_to_domain(group)

    async def configure_policy(
        self,
        provider_slug: str,
        external_id: str,
        group_slug: str,
        operation: EconomicOperation,
        decision: PolicyDecision,
    ) -> EconomicPolicy:
        async with self._transaction() as transaction:
            session, revision, now = transaction

            provider = await self._provider(
                session,
                provider_slug,
            )

            model = await self._model(
                session,
                provider.id,
                external_id,
            )

            group = await self._find_group(
                session,
                provider.id,
                group_slug,
            )

            if group is None:
                raise CatalogNotFoundError("Quota group was not found.")

            if (
                decision.classification == EconomicClassification.FREE_CONFIRMED
                and decision.expires_at <= now
            ):
                raise DomainValidationError("Free policy must have a future expiration.")

            policy = await self._find_policy(
                session,
                model.id,
                operation,
            )

            previous: dict[str, object] | None = None

            if policy is None:
                policy = AIEconomicPolicy(
                    model_id=model.id,
                    group_id=group.id,
                    operation=operation.value,
                )

                session.add(policy)

            else:
                if policy.group_id != group.id:
                    raise DomainValidationError("Changing a policy quota group is not permitted.")

                previous = {
                    "classification": policy.classification,
                    "expires_at": normalize_datetime(
                        policy.expires_at,
                    ).isoformat(),
                    "allow_inference": policy.allow_inference,
                    "allow_probe": policy.allow_probe,
                    "revision": policy.revision,
                }

            policy.classification = decision.classification.value
            policy.reference = decision.reference
            policy.expires_at = decision.expires_at.astimezone(UTC)
            policy.allow_inference = decision.allow_inference
            policy.allow_probe = decision.allow_probe
            policy.revision = revision

            await session.flush()

            self._audit(
                session,
                provider,
                AuditAction.ECONOMIC_POLICY_CONFIGURED,
                {
                    "policy_id": str(policy.id),
                    "group_id": str(group.id),
                    "operation": operation.value,
                    "previous": previous,
                    "classification": policy.classification,
                    "expires_at": policy.expires_at.isoformat(),
                    "allow_inference": policy.allow_inference,
                    "allow_probe": policy.allow_probe,
                    "economic_revision": revision,
                },
                model_id=model.id,
            )

            return policy_to_domain(policy)

    async def list_groups(
        self,
        provider_slug: str,
    ) -> list[QuotaGroup]:
        async with self._database.session() as session:
            provider = await self._provider(
                session,
                provider_slug,
            )

            records = await session.scalars(
                select(AIQuotaGroup)
                .where(
                    AIQuotaGroup.provider_id == provider.id,
                )
                .order_by(AIQuotaGroup.slug)
            )

            return [group_to_domain(record) for record in records]

    async def list_policies(
        self,
        provider_slug: str,
        external_id: str,
    ) -> list[EconomicPolicy]:
        async with self._database.session() as session:
            provider = await self._provider(
                session,
                provider_slug,
            )

            model = await self._model(
                session,
                provider.id,
                external_id,
            )

            records = await session.scalars(
                select(AIEconomicPolicy)
                .where(
                    AIEconomicPolicy.model_id == model.id,
                )
                .order_by(AIEconomicPolicy.operation)
            )

            return [policy_to_domain(record) for record in records]

    async def _consumption(
        self,
        session: AsyncSession,
        group_id: UUID,
        now: datetime,
        exclude_id: UUID | None = None,
    ) -> QuotaConsumption:
        minute_start = now - MINUTE_WINDOW
        day_start = now - DAILY_WINDOW

        recent = AIUsageReservation.accounted_at > minute_start

        statement = select(
            func.coalesce(
                func.sum(case((recent, 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (recent, AIUsageReservation.accounted_tokens),
                        else_=0,
                    )
                ),
                0,
            ),
            func.count(AIUsageReservation.id),
        ).where(
            AIUsageReservation.group_id == group_id,
            AIUsageReservation.status != ReservationStatus.CANCELLED.value,
            AIUsageReservation.accounted_at > day_start,
        )

        if exclude_id is not None:
            statement = statement.where(
                AIUsageReservation.id != exclude_id,
            )

        result = await session.execute(statement)
        minute_requests, minute_tokens, daily_requests = result.one()

        return QuotaConsumption(
            minute_requests=int(minute_requests),
            minute_tokens=int(minute_tokens),
            daily_requests=int(daily_requests),
        )

    async def _ensure_group_ready(
        self,
        session: AsyncSession,
        group: AIQuotaGroup,
        now: datetime,
    ) -> None:
        if group.blocked:
            raise EconomicPolicyDenied("Quota group requires administrative review.")

        statement = (
            select(
                AIUsageReservation.id,
            )
            .where(
                AIUsageReservation.group_id == group.id,
                AIUsageReservation.status == ReservationStatus.DISPATCHED.value,
                AIUsageReservation.dispatched_at <= now - MINUTE_WINDOW,
            )
            .limit(1)
        )

        result = await session.execute(statement)

        if result.scalar_one_or_none() is not None:
            raise EconomicPolicyDenied("An old dispatched reservation requires reconciliation.")

    def _ensure_execution(
        self,
        provider: AIProvider,
        model: AIModel,
        policy: AIEconomicPolicy,
        group: AIQuotaGroup,
        mode: ExecutionMode,
        now: datetime,
    ) -> None:
        if (
            model.provider_id != provider.id
            or group.provider_id != provider.id
            or policy.model_id != model.id
            or policy.group_id != group.id
        ):
            raise EconomicPolicyDenied("Economic policy ownership is inconsistent.")

        ensure_policy_allows(
            policy_to_domain(policy).decision,
            mode,
            now,
        )

        if mode == ExecutionMode.INFERENCE:
            if not provider.enabled or not model.enabled:
                raise EconomicPolicyDenied("Provider or model is administratively disabled.")

            if not model.available:
                raise EconomicPolicyDenied("Model availability is not confirmed.")

    async def reserve(
        self,
        provider_slug: str,
        external_id: str,
        request: UsageRequest,
    ) -> UsageReservation:
        async with self._transaction() as transaction:
            session, _, now = transaction

            provider = await self._provider(
                session,
                provider_slug,
            )

            model = await self._model(
                session,
                provider.id,
                external_id,
            )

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

    async def dispatch(
        self,
        reservation_id: UUID,
    ) -> UsageReservation:
        async with self._transaction() as transaction:
            session, _, now = transaction

            record = await self._reservation(
                session,
                reservation_id,
            )

            if record.status != ReservationStatus.RESERVED.value:
                raise ReservationConflict("Only reserved operations can be dispatched.")

            if normalize_datetime(record.created_at) <= now - MINUTE_WINDOW:
                raise ReservationConflict("Reservation expired before dispatch.")

            policy = await session.get(
                AIEconomicPolicy,
                record.policy_id,
            )

            group = await session.get(
                AIQuotaGroup,
                record.group_id,
            )

            model = await session.get(
                AIModel,
                record.model_id,
            )

            if policy is None or group is None or model is None:
                raise EconomicPolicyDenied("Reservation dependencies are unavailable.")

            provider = await session.get(
                AIProvider,
                model.provider_id,
            )

            if provider is None:
                raise EconomicPolicyDenied("Reservation provider is unavailable.")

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
                ExecutionMode(record.mode),
                now,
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

    async def finalize(
        self,
        reservation_id: UUID,
        actual_tokens: int | None,
    ) -> UsageReservation:
        if actual_tokens is not None and not 0 <= actual_tokens <= 2_147_483_647:
            raise DomainValidationError("Actual usage is outside the supported range.")

        async with self._transaction() as transaction:
            session, revision, now = transaction

            record = await self._reservation(
                session,
                reservation_id,
            )

            if record.status == ReservationStatus.FINALIZED.value:
                if record.actual_tokens != actual_tokens:
                    raise ReservationConflict("Reservation was finalized with different usage.")

                return reservation_to_domain(record)

            if record.status != ReservationStatus.DISPATCHED.value:
                raise ReservationConflict("Only dispatched operations can be finalized.")

            group = await session.get(
                AIQuotaGroup,
                record.group_id,
            )

            if group is None:
                raise EconomicPolicyDenied("Reservation quota group is unavailable.")

            if actual_tokens is not None:
                record.accounted_tokens = max(
                    record.reserved_tokens,
                    actual_tokens,
                )

            record.actual_tokens = actual_tokens
            record.finalized_at = now
            record.status = ReservationStatus.FINALIZED.value

            if actual_tokens is None or actual_tokens > record.reserved_tokens:
                provider = await session.get(
                    AIProvider,
                    group.provider_id,
                )

                if provider is None:
                    raise EconomicPolicyDenied("Quota group provider is unavailable.")

                group.blocked = True
                group.revision = revision

                self._audit(
                    session,
                    provider,
                    AuditAction.QUOTA_GROUP_BLOCKED,
                    {
                        "group_id": str(group.id),
                        "reservation_id": str(record.id),
                        "reserved_tokens": record.reserved_tokens,
                        "actual_tokens": actual_tokens,
                        "reason": (
                            "unknown_usage" if actual_tokens is None else "reservation_exceeded"
                        ),
                    },
                    model_id=record.model_id,
                )

            await session.flush()

            return reservation_to_domain(record)

    async def cancel(
        self,
        reservation_id: UUID,
    ) -> UsageReservation:
        async with self._transaction() as transaction:
            session, _, now = transaction

            record = await self._reservation(
                session,
                reservation_id,
            )

            if record.status == ReservationStatus.CANCELLED.value:
                return reservation_to_domain(record)

            if record.status != ReservationStatus.RESERVED.value:
                raise ReservationConflict("Dispatched operations cannot release their reservation.")

            record.status = ReservationStatus.CANCELLED.value
            record.finalized_at = now

            await session.flush()

            return reservation_to_domain(record)
