import asyncio
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.catalog_admin import (
    CatalogAdminService,
)
from vaguito.modules.ai.application.economic_governance import (
    EconomicGovernanceService,
)
from vaguito.modules.ai.domain.administration import AuditAction
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    EconomicPolicyDenied,
    ExecutionMode,
    PolicyDecision,
    QuotaExceeded,
    QuotaLimits,
    ReservationConflict,
    ReservationStatus,
    UsageRequest,
    UsageReservation,
)
from vaguito.modules.ai.domain.exceptions import (
    DomainValidationError,
)
from vaguito.modules.ai.infrastructure.composition import (
    build_catalog_admin,
)
from vaguito.modules.ai.infrastructure.repositories.economics import (
    SQLAlchemyEconomicRepository,
)

PROVIDER = "test-provider"
MODEL = "models/test-model"
SECOND_MODEL = "models/second-model"
GROUP = "shared"

START = datetime(
    2026,
    12,
    15,
    12,
    tzinfo=UTC,
)

LIMITS = QuotaLimits(
    rpm=2,
    tpm=1000,
    rpd=5,
)


@dataclass(slots=True)
class TestClock:
    now: datetime = START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, delta: timedelta) -> None:
        self.now += delta


@dataclass(frozen=True, slots=True)
class EconomicContext:
    database: Database
    admin: CatalogAdminService
    service: EconomicGovernanceService
    clock: TestClock


@pytest.fixture
async def economic_context(
    migrated_database: None,
) -> AsyncGenerator[EconomicContext, None]:
    database = Database(
        get_settings().database_url,
    )

    try:
        admin = build_catalog_admin(
            database,
            get_settings(),
        )

        await admin.register_provider(
            slug=PROVIDER,
            display_name="Test Provider",
            adapter="gemini",
            credential_ref="VAGUITO_SECRET_TEST",
        )

        for external_id in (MODEL, SECOND_MODEL):
            await admin.register_model(
                provider_slug=PROVIDER,
                external_id=external_id,
                display_name=external_id,
            )

        clock = TestClock()

        service = EconomicGovernanceService(
            SQLAlchemyEconomicRepository(
                database,
                clock=clock,
            ),
        )

        await service.configure_group(
            provider_slug=PROVIDER,
            group_slug=GROUP,
            limits=LIMITS,
        )

        yield EconomicContext(
            database=database,
            admin=admin,
            service=service,
            clock=clock,
        )

    finally:
        await database.close()


async def authorize(
    context: EconomicContext,
    external_id: str = MODEL,
    *,
    classification: EconomicClassification = (EconomicClassification.FREE_CONFIRMED),
    allow_inference: bool = False,
    operation: EconomicOperation = (EconomicOperation.GENERATE_CONTENT),
    expires_at: datetime | None = None,
) -> None:
    await context.service.configure_policy(
        provider_slug=PROVIDER,
        external_id=external_id,
        group_slug=GROUP,
        operation=operation,
        decision=PolicyDecision(
            classification=classification,
            reference="Simulated free-tier policy",
            expires_at=(
                expires_at if expires_at is not None else context.clock.now + timedelta(days=30)
            ),
            allow_probe=(classification == EconomicClassification.FREE_CONFIRMED),
            allow_inference=allow_inference,
        ),
    )


async def reserve(
    context: EconomicContext,
    tokens: int = 100,
    external_id: str = MODEL,
    mode: ExecutionMode = ExecutionMode.PROBE,
    operation: EconomicOperation = (EconomicOperation.GENERATE_CONTENT),
) -> UsageReservation:
    return await context.service.reserve(
        provider_slug=PROVIDER,
        external_id=external_id,
        request=UsageRequest(
            operation=operation,
            mode=mode,
            estimated_tokens=tokens,
        ),
    )


async def test_missing_policy_denies_reservation(
    economic_context: EconomicContext,
) -> None:
    with pytest.raises(EconomicPolicyDenied):
        await reserve(economic_context)


async def test_policy_is_operation_specific(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)

    with pytest.raises(EconomicPolicyDenied):
        await reserve(
            context,
            operation=EconomicOperation.EMBED_CONTENT,
        )


async def test_probe_reservation_and_reconciliation(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)

    reservation = await reserve(context, 400)

    assert reservation.status == ReservationStatus.RESERVED
    assert reservation.reserved_tokens == 400

    dispatched = await context.service.dispatch(
        reservation.id,
    )

    assert dispatched.status == ReservationStatus.DISPATCHED

    finalized = await context.service.finalize(
        reservation.id,
        250,
    )

    assert finalized.status == ReservationStatus.FINALIZED
    assert finalized.actual_tokens == 250
    assert finalized.accounted_tokens == 400

    assert (
        await context.service.finalize(
            reservation.id,
            250,
        )
        == finalized
    )


async def test_disabled_model_blocks_normal_inference(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(
        context,
        allow_inference=True,
    )

    with pytest.raises(EconomicPolicyDenied):
        await reserve(
            context,
            mode=ExecutionMode.INFERENCE,
        )


async def test_cancellation_releases_quota(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)

    reservation = await reserve(context, 1000)

    with pytest.raises(QuotaExceeded):
        await reserve(context, 1)

    cancelled = await context.service.cancel(
        reservation.id,
    )

    assert cancelled.status == ReservationStatus.CANCELLED

    replacement = await reserve(context, 1000)

    assert replacement.id != reservation.id


async def test_dispatched_reservation_cannot_be_cancelled(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)

    reservation = await reserve(context)

    await context.service.dispatch(
        reservation.id,
    )

    with pytest.raises(ReservationConflict):
        await context.service.cancel(
            reservation.id,
        )

    with pytest.raises(ReservationConflict):
        await context.service.dispatch(
            reservation.id,
        )


async def test_shared_quota_covers_multiple_models(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)
    await authorize(context, SECOND_MODEL)

    await reserve(context, 700)

    with pytest.raises(QuotaExceeded, match="TPM"):
        await reserve(
            context,
            301,
            SECOND_MODEL,
        )


async def test_concurrent_requests_cannot_overbook(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)

    results = await asyncio.gather(
        reserve(context, 700),
        reserve(context, 700),
        return_exceptions=True,
    )

    assert sum(isinstance(result, UsageReservation) for result in results) == 1

    assert sum(isinstance(result, QuotaExceeded) for result in results) == 1


async def test_policy_revocation_invalidates_reservation(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)

    reservation = await reserve(context)

    await authorize(
        context,
        classification=EconomicClassification.REVOKED,
    )

    with pytest.raises(ReservationConflict):
        await context.service.dispatch(
            reservation.id,
        )

    with pytest.raises(EconomicPolicyDenied):
        await reserve(context)


async def test_group_change_invalidates_reservation(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)

    reservation = await reserve(context)

    await context.service.configure_group(
        provider_slug=PROVIDER,
        group_slug=GROUP,
        limits=QuotaLimits(
            rpm=1,
            tpm=500,
            rpd=5,
        ),
    )

    with pytest.raises(ReservationConflict):
        await context.service.dispatch(
            reservation.id,
        )


async def test_policy_expiration_blocks_dispatch(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(
        context,
        expires_at=context.clock.now + timedelta(seconds=10),
    )

    reservation = await reserve(context)

    context.clock.advance(
        timedelta(seconds=10),
    )

    with pytest.raises(EconomicPolicyDenied):
        await context.service.dispatch(
            reservation.id,
        )


async def test_expired_reservation_cannot_be_dispatched(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)

    reservation = await reserve(context)

    context.clock.advance(
        timedelta(minutes=1),
    )

    with pytest.raises(ReservationConflict):
        await context.service.dispatch(
            reservation.id,
        )


async def test_daily_window_does_not_reset_each_minute(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)

    for _ in range(5):
        reservation = await reserve(context)

        await context.service.dispatch(
            reservation.id,
        )

        await context.service.finalize(
            reservation.id,
            50,
        )

        context.clock.advance(
            timedelta(minutes=1),
        )

    with pytest.raises(QuotaExceeded, match="RPD"):
        await reserve(context)

    context.clock.advance(
        timedelta(hours=24),
    )

    assert (await reserve(context)).status == ReservationStatus.RESERVED


@pytest.mark.parametrize(
    "actual_tokens",
    [None, 401],
)
async def test_unexpected_usage_blocks_group(
    economic_context: EconomicContext,
    actual_tokens: int | None,
) -> None:
    context = economic_context

    await authorize(context)

    reservation = await reserve(context, 400)

    await context.service.dispatch(
        reservation.id,
    )

    finalized = await context.service.finalize(
        reservation.id,
        actual_tokens,
    )

    assert finalized.accounted_tokens == (
        max(400, actual_tokens) if actual_tokens is not None else 400
    )

    groups = await context.service.list_groups(
        PROVIDER,
    )

    assert groups[0].blocked is True

    with pytest.raises(EconomicPolicyDenied):
        await reserve(context)

    events = await context.admin.list_audit_events(
        PROVIDER,
        10,
    )

    assert events[0].action == AuditAction.QUOTA_GROUP_BLOCKED


async def test_old_dispatched_request_requires_reconciliation(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)

    reservation = await reserve(context)

    await context.service.dispatch(
        reservation.id,
    )

    context.clock.advance(
        timedelta(minutes=1),
    )

    with pytest.raises(EconomicPolicyDenied):
        await reserve(context)

    await context.service.finalize(
        reservation.id,
        50,
    )

    assert (await reserve(context)).status == ReservationStatus.RESERVED


async def test_clock_regression_fails_closed(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)

    context.clock.now -= timedelta(seconds=1)

    with pytest.raises(
        EconomicPolicyDenied,
        match="clock",
    ):
        await reserve(context)


async def test_policy_cannot_move_to_another_quota_group(
    economic_context: EconomicContext,
) -> None:
    context = economic_context

    await authorize(context)

    await context.service.configure_group(
        provider_slug=PROVIDER,
        group_slug="another-group",
        limits=LIMITS,
    )

    with pytest.raises(DomainValidationError):
        await context.service.configure_policy(
            provider_slug=PROVIDER,
            external_id=MODEL,
            group_slug="another-group",
            operation=EconomicOperation.GENERATE_CONTENT,
            decision=PolicyDecision(
                classification=EconomicClassification.FREE_CONFIRMED,
                reference="Attempted quota group reassignment",
                expires_at=START + timedelta(days=30),
                allow_probe=True,
            ),
        )
