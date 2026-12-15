import asyncio
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from vaguito.cli.recovery import (
    build_parser,
    execute,
)
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.catalog_admin import (
    CatalogAdminService,
)
from vaguito.modules.ai.application.economic_governance import (
    EconomicGovernanceService,
)
from vaguito.modules.ai.application.recovery_schemas import (
    ReservationRecordOutput,
)
from vaguito.modules.ai.application.reservation_recovery import (
    ReservationRecoveryService,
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
    CatalogNotFoundError,
    DomainValidationError,
)
from vaguito.modules.ai.domain.recovery import (
    RecoveryCommand,
    RecoveryDisposition,
)
from vaguito.modules.ai.infrastructure.composition import (
    build_catalog_admin,
)
from vaguito.modules.ai.infrastructure.repositories.catalog import (
    SQLAlchemyCatalogSyncRepository,
)
from vaguito.modules.ai.infrastructure.repositories.economics import (
    SQLAlchemyEconomicRepository,
)
from vaguito.modules.ai.infrastructure.repositories.recovery import (
    SQLAlchemyReservationRecoveryRepository,
)

PROVIDER = "recovery-provider"
MODEL = "models/recovery-example"
GROUP = "recovery-quota"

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
class MutableClock:
    now: datetime = START

    def __call__(self) -> datetime:
        return self.now

    def advance(
        self,
        delta: timedelta,
    ) -> None:
        self.now += delta


@dataclass(frozen=True, slots=True)
class RecoveryContext:
    database: Database
    admin: CatalogAdminService
    economics: EconomicGovernanceService
    recovery: ReservationRecoveryService
    clock: MutableClock
    provider_id: UUID


@pytest.fixture
async def recovery_context(
    migrated_database: None,
) -> AsyncGenerator[RecoveryContext, None]:
    database = Database(
        get_settings().database_url,
    )

    try:
        admin = build_catalog_admin(
            database,
            get_settings(),
        )

        provider = await admin.register_provider(
            slug=PROVIDER,
            display_name="Recovery Provider",
            adapter="gemini",
            credential_ref="VAGUITO_SECRET_TEST",
        )

        await admin.register_model(
            provider_slug=PROVIDER,
            external_id=MODEL,
            display_name="Recovery Model",
        )

        clock = MutableClock()

        economics = EconomicGovernanceService(
            SQLAlchemyEconomicRepository(
                database,
                clock=clock,
            ),
        )

        recovery = ReservationRecoveryService(
            SQLAlchemyReservationRecoveryRepository(
                database,
                clock=clock,
            ),
        )

        await economics.configure_group(
            provider_slug=PROVIDER,
            group_slug=GROUP,
            limits=LIMITS,
        )

        await economics.configure_policy(
            provider_slug=PROVIDER,
            external_id=MODEL,
            group_slug=GROUP,
            operation=EconomicOperation.GENERATE_CONTENT,
            decision=PolicyDecision(
                classification=(EconomicClassification.FREE_CONFIRMED),
                reference="Simulated recovery test policy",
                expires_at=START + timedelta(days=30),
                allow_probe=True,
            ),
        )

        yield RecoveryContext(
            database=database,
            admin=admin,
            economics=economics,
            recovery=recovery,
            clock=clock,
            provider_id=provider.id,
        )

    finally:
        await database.close()


async def reserve(
    context: RecoveryContext,
    tokens: int = 100,
) -> UsageReservation:
    return await context.economics.reserve(
        provider_slug=PROVIDER,
        external_id=MODEL,
        request=UsageRequest(
            operation=EconomicOperation.GENERATE_CONTENT,
            mode=ExecutionMode.PROBE,
            estimated_tokens=tokens,
        ),
    )


def recovery_command(
    reservation_id: UUID,
    *,
    provider_slug: str = PROVIDER,
    minimum_age_seconds: int = 120,
) -> RecoveryCommand:
    return RecoveryCommand(
        provider_slug=provider_slug,
        reservation_id=reservation_id,
        minimum_age_seconds=minimum_age_seconds,
        reference="Simulated interrupted execution",
        confirm_offline=True,
    )


async def test_ledger_inspection(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    reservation = await reserve(context)

    records = await context.recovery.list_records(
        provider_slug=PROVIDER,
    )

    assert len(records) == 1

    record = records[0]

    assert record.provider_slug == PROVIDER
    assert record.external_id == MODEL
    assert record.group_slug == GROUP
    assert record.reservation == reservation

    inspected = await context.recovery.get_record(
        provider_slug=PROVIDER,
        reservation_id=reservation.id,
    )

    assert inspected == record


async def test_ledger_filters_by_status(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    reservation = await reserve(context)

    await context.economics.dispatch(
        reservation.id,
    )

    pending = await reserve(context)

    reserved_records = await context.recovery.list_records(
        provider_slug=PROVIDER,
        status=ReservationStatus.RESERVED,
    )

    dispatched_records = await context.recovery.list_records(
        provider_slug=PROVIDER,
        status=ReservationStatus.DISPATCHED,
    )

    assert len(reserved_records) == 1
    assert len(dispatched_records) == 1

    assert reserved_records[0].reservation.id == pending.id

    assert dispatched_records[0].reservation.id == reservation.id


async def test_ledger_respects_limit(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    await reserve(context)
    await reserve(context)

    records = await context.recovery.list_records(
        provider_slug=PROVIDER,
        limit=1,
    )

    assert len(records) == 1


async def test_provider_scope_is_enforced(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    reservation = await reserve(context)

    await context.admin.register_provider(
        slug="another-provider",
        display_name="Another Provider",
        adapter="gemini",
        credential_ref="VAGUITO_SECRET_OTHER",
    )

    records = await context.recovery.list_records(
        provider_slug="another-provider",
    )

    assert records == []

    with pytest.raises(CatalogNotFoundError):
        await context.recovery.get_record(
            provider_slug="another-provider",
            reservation_id=reservation.id,
        )

    context.clock.advance(
        timedelta(seconds=120),
    )

    with pytest.raises(CatalogNotFoundError):
        await context.recovery.recover(
            recovery_command(
                reservation.id,
                provider_slug="another-provider",
            )
        )

    original = await context.recovery.get_record(
        provider_slug=PROVIDER,
        reservation_id=reservation.id,
    )

    assert original.reservation.status == ReservationStatus.RESERVED


async def test_missing_reservation_is_rejected(
    recovery_context: RecoveryContext,
) -> None:
    with pytest.raises(CatalogNotFoundError):
        await recovery_context.recovery.get_record(
            provider_slug=PROVIDER,
            reservation_id=uuid4(),
        )


@pytest.mark.parametrize(
    "limit",
    [0, 1001],
)
async def test_invalid_ledger_limit(
    recovery_context: RecoveryContext,
    limit: int,
) -> None:
    with pytest.raises(DomainValidationError):
        await recovery_context.recovery.list_records(
            provider_slug=PROVIDER,
            limit=limit,
        )


async def test_recovery_age_cannot_bypass_window(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    reservation = await reserve(context)

    context.clock.advance(
        timedelta(minutes=5),
    )

    with pytest.raises(
        DomainValidationError,
        match="window",
    ):
        await context.recovery.recover(
            recovery_command(
                reservation.id,
                minimum_age_seconds=59,
            )
        )


async def test_young_reservation_cannot_be_recovered(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    reservation = await reserve(context)

    context.clock.advance(
        timedelta(seconds=119),
    )

    with pytest.raises(
        ReservationConflict,
        match="minimum",
    ):
        await context.recovery.recover(
            recovery_command(reservation.id),
        )

    record = await context.recovery.get_record(
        provider_slug=PROVIDER,
        reservation_id=reservation.id,
    )

    assert record.reservation.status == ReservationStatus.RESERVED

    context.clock.advance(
        timedelta(seconds=1),
    )

    result = await context.recovery.recover(
        recovery_command(reservation.id),
    )

    assert result.changed is True

    assert result.disposition == RecoveryDisposition.CANCELLED


async def test_dispatch_age_is_used_for_recovery(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    reservation = await reserve(context)

    context.clock.advance(
        timedelta(seconds=30),
    )

    await context.economics.dispatch(
        reservation.id,
    )

    context.clock.advance(
        timedelta(seconds=100),
    )

    with pytest.raises(ReservationConflict):
        await context.recovery.recover(
            recovery_command(reservation.id),
        )

    context.clock.advance(
        timedelta(seconds=20),
    )

    result = await context.recovery.recover(
        recovery_command(reservation.id),
    )

    assert result.disposition == RecoveryDisposition.FINALIZED_UNKNOWN


async def test_recovered_reservation_releases_daily_quota(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    await context.economics.configure_group(
        provider_slug=PROVIDER,
        group_slug=GROUP,
        limits=QuotaLimits(
            rpm=2,
            tpm=1000,
            rpd=1,
        ),
    )

    reservation = await reserve(context)

    context.clock.advance(
        timedelta(seconds=120),
    )

    with pytest.raises(
        QuotaExceeded,
        match="RPD",
    ):
        await reserve(context)

    result = await context.recovery.recover(
        recovery_command(reservation.id),
    )

    assert result.record.reservation.status == ReservationStatus.CANCELLED

    replacement = await reserve(context)

    assert replacement.id != reservation.id

    events = await context.admin.list_audit_events(
        PROVIDER,
        20,
    )

    assert events[0].action == AuditAction.RESERVATION_RECOVERED


async def test_dispatched_recovery_preserves_usage_and_blocks(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    reservation = await reserve(
        context,
        400,
    )

    await context.economics.dispatch(
        reservation.id,
    )

    context.clock.advance(
        timedelta(seconds=120),
    )

    result = await context.recovery.recover(
        recovery_command(reservation.id),
    )

    recovered = result.record.reservation

    assert result.disposition == RecoveryDisposition.FINALIZED_UNKNOWN

    assert recovered.status == ReservationStatus.FINALIZED
    assert recovered.actual_tokens is None
    assert recovered.reserved_tokens == 400
    assert recovered.accounted_tokens == 400
    assert recovered.finalized_at == context.clock.now

    groups = await context.economics.list_groups(
        PROVIDER,
    )

    assert groups[0].blocked is True

    with pytest.raises(EconomicPolicyDenied):
        await reserve(context)

    events = await context.admin.list_audit_events(
        PROVIDER,
        20,
    )

    assert events[0].action == AuditAction.RESERVATION_RECOVERED

    assert events[1].action == AuditAction.QUOTA_GROUP_BLOCKED

    assert events[0].details["reservation_id"] == str(reservation.id)


@pytest.mark.parametrize(
    "dispatch_first",
    [False, True],
)
async def test_recovery_is_idempotent(
    recovery_context: RecoveryContext,
    dispatch_first: bool,
) -> None:
    context = recovery_context

    reservation = await reserve(context)

    if dispatch_first:
        await context.economics.dispatch(
            reservation.id,
        )

    context.clock.advance(
        timedelta(seconds=120),
    )

    command = recovery_command(
        reservation.id,
    )

    first = await context.recovery.recover(
        command,
    )

    events_before = await context.admin.list_audit_events(
        PROVIDER,
        100,
    )

    second = await context.recovery.recover(
        command,
    )

    events_after = await context.admin.list_audit_events(
        PROVIDER,
        100,
    )

    assert first.changed is True
    assert second.changed is False

    assert second.disposition == RecoveryDisposition.ALREADY_TERMINAL

    assert first.record == second.record
    assert events_before == events_after


async def test_known_finalized_usage_is_preserved(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    reservation = await reserve(context)

    await context.economics.dispatch(
        reservation.id,
    )

    original = await context.economics.finalize(
        reservation.id,
        50,
    )

    result = await context.recovery.recover(
        recovery_command(reservation.id),
    )

    assert result.changed is False
    assert result.record.reservation == original
    assert result.record.reservation.actual_tokens == 50

    groups = await context.economics.list_groups(
        PROVIDER,
    )

    assert groups[0].blocked is False


async def test_concurrent_recovery_changes_state_once(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    reservation = await reserve(context)

    await context.economics.dispatch(
        reservation.id,
    )

    context.clock.advance(
        timedelta(seconds=120),
    )

    command = recovery_command(
        reservation.id,
    )

    results = await asyncio.gather(
        context.recovery.recover(command),
        context.recovery.recover(command),
    )

    assert sum(result.changed for result in results) == 1

    assert results[0].record.reservation == results[1].record.reservation

    events = await context.admin.list_audit_events(
        PROVIDER,
        100,
    )

    recovery_events = [
        event for event in events if event.action == AuditAction.RESERVATION_RECOVERED
    ]

    assert len(recovery_events) == 1


async def test_recovery_rolls_back_on_audit_failure(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    reservation = await reserve(context)

    await context.economics.dispatch(
        reservation.id,
    )

    context.clock.advance(
        timedelta(seconds=120),
    )

    catalog = SQLAlchemyCatalogSyncRepository(
        context.database,
    )

    before = await catalog.get_snapshot(
        context.provider_id,
    )

    with (
        patch.object(
            SQLAlchemyReservationRecoveryRepository,
            "_audit",
            side_effect=RuntimeError(
                "Simulated audit failure",
            ),
        ),
        pytest.raises(RuntimeError),
    ):
        await context.recovery.recover(
            recovery_command(reservation.id),
        )

    after = await catalog.get_snapshot(
        context.provider_id,
    )

    assert before.revision == after.revision

    record = await context.recovery.get_record(
        provider_slug=PROVIDER,
        reservation_id=reservation.id,
    )

    assert record.reservation.status == ReservationStatus.DISPATCHED

    assert record.reservation.finalized_at is None

    groups = await context.economics.list_groups(
        PROVIDER,
    )

    assert groups[0].blocked is False


async def test_clock_regression_blocks_recovery(
    recovery_context: RecoveryContext,
) -> None:
    context = recovery_context

    reservation = await reserve(context)

    context.clock.now -= timedelta(
        seconds=1,
    )

    with pytest.raises(
        EconomicPolicyDenied,
        match="clock",
    ):
        await context.recovery.recover(
            recovery_command(reservation.id),
        )


async def test_cli_serializes_persisted_reservation(
    recovery_context: RecoveryContext,
    capsys: pytest.CaptureFixture[str],
) -> None:
    context = recovery_context

    reservation = await reserve(context)

    args = build_parser().parse_args(
        [
            "show",
            "--provider",
            PROVIDER,
            "--reservation",
            str(reservation.id),
        ]
    )

    await execute(
        args,
        context.recovery,
    )

    output = ReservationRecordOutput.model_validate_json(
        capsys.readouterr().out,
    )

    assert output.reservation.id == reservation.id
    assert output.provider_slug == PROVIDER

    assert output.reservation.status == ReservationStatus.RESERVED
