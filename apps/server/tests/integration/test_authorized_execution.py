import asyncio
from collections.abc import AsyncGenerator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import update
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.catalog_admin import (
    CatalogAdminService,
)
from vaguito.modules.ai.application.economic_governance import (
    EconomicGovernanceService,
)
from vaguito.modules.ai.domain.authorized_execution import (
    AuthorizedExecution,
    DuplicateExecutionError,
)
from vaguito.modules.ai.domain.capabilities import (
    EvidenceDecision,
    EvidenceKind,
)
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    EconomicPolicyDenied,
    ExecutionMode,
    PolicyDecision,
    QuotaLimits,
    ReservationConflict,
    ReservationStatus,
    UsageRequest,
    UsageReservation,
)
from vaguito.modules.ai.domain.enums import ModelCapability, RoutePurpose
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionAuthorizationError,
)
from vaguito.modules.ai.domain.inference import TokenEstimate
from vaguito.modules.ai.domain.routing import RoutingCandidate
from vaguito.modules.ai.domain.routing_authorization import RoutingAuthorization
from vaguito.modules.ai.infrastructure.composition import (
    build_catalog_admin,
)
from vaguito.modules.ai.infrastructure.models import AIModel, AIRoute
from vaguito.modules.ai.infrastructure.repositories.authorized_execution import (
    SQLAlchemyAuthorizedExecutionRepository,
)
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    SQLAlchemyCapabilityRepository,
)
from vaguito.modules.ai.infrastructure.repositories.economics import (
    SQLAlchemyEconomicRepository,
)
from vaguito.modules.ai.infrastructure.repositories.execution_targets import (
    SQLAlchemyExecutionTargetRepository,
)
from vaguito.modules.ai.infrastructure.repositories.recovery import (
    SQLAlchemyReservationRecoveryRepository,
)

PROVIDER = "authorized-provider"
MODEL = "models/authorized-example"
GROUP = "authorized-quota"

START = datetime(
    2026,
    12,
    15,
    12,
    tzinfo=UTC,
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
class AuthorizationContext:
    database: Database
    admin: CatalogAdminService
    economics: EconomicGovernanceService
    repository: SQLAlchemyAuthorizedExecutionRepository
    targets: SQLAlchemyExecutionTargetRepository
    capabilities: SQLAlchemyCapabilityRepository
    recovery: SQLAlchemyReservationRecoveryRepository
    clock: MutableClock


@pytest.fixture
async def authorization_context(
    migrated_database: None,
) -> AsyncGenerator[AuthorizationContext, None]:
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
            display_name="Authorization Provider",
            adapter="gemini",
            credential_ref="VAGUITO_SECRET_TEST",
        )

        model = await admin.register_model(
            provider_slug=PROVIDER,
            external_id=MODEL,
            display_name="Authorization Model",
        )

        # Test fixture only: simulate discovered availability.
        async with database.session() as session, session.begin():
            await session.execute(
                update(AIModel)
                .where(
                    AIModel.id == model.id,
                )
                .values(
                    available=True,
                )
            )

        await admin.set_provider_enabled(
            provider_slug=PROVIDER,
            enabled=True,
        )

        await admin.set_model_enabled(
            provider_slug=PROVIDER,
            external_id=MODEL,
            enabled=True,
        )

        clock = MutableClock()

        economics = EconomicGovernanceService(
            SQLAlchemyEconomicRepository(
                database,
                clock=clock,
            )
        )

        repository = SQLAlchemyAuthorizedExecutionRepository(
            database,
            clock=clock,
        )

        targets = SQLAlchemyExecutionTargetRepository(
            database,
        )

        capabilities = SQLAlchemyCapabilityRepository(
            database,
        )

        recovery = SQLAlchemyReservationRecoveryRepository(
            database,
            clock=clock,
        )

        await economics.configure_group(
            provider_slug=PROVIDER,
            group_slug=GROUP,
            limits=QuotaLimits(
                rpm=5,
                tpm=1000,
                rpd=20,
            ),
        )

        await economics.configure_policy(
            provider_slug=PROVIDER,
            external_id=MODEL,
            group_slug=GROUP,
            operation=EconomicOperation.GENERATE_CONTENT,
            decision=PolicyDecision(
                classification=(EconomicClassification.FREE_CONFIRMED),
                reference="Simulated authorization policy",
                expires_at=START + timedelta(days=1),
                allow_probe=True,
                allow_inference=True,
            ),
        )

        yield AuthorizationContext(
            database=database,
            admin=admin,
            economics=economics,
            repository=repository,
            targets=targets,
            capabilities=capabilities,
            recovery=recovery,
            clock=clock,
        )

    finally:
        await database.close()


async def build_execution(
    context: AuthorizationContext,
    *,
    mode: ExecutionMode = ExecutionMode.PROBE,
    tokens: int = 100,
) -> AuthorizedExecution:
    target = await context.targets.resolve(
        PROVIDER,
        MODEL,
    )

    return AuthorizedExecution(
        request_id=uuid4(),
        target=target,
        usage=UsageRequest(
            operation=EconomicOperation.GENERATE_CONTENT,
            mode=mode,
            estimated_tokens=tokens,
        ),
    )


async def verify_text(
    context: AuthorizationContext,
    expires_in: timedelta = timedelta(minutes=5),
) -> None:
    now = context.clock.now

    await context.capabilities.append(
        PROVIDER,
        MODEL,
        EvidenceDecision(
            capability=ModelCapability.TEXT,
            kind=EvidenceKind.TECHNICAL_PROBE,
            reference="Simulated technical verification",
            recorded_at=now,
            observed_at=now,
            expires_at=now + expires_in,
        ),
    )


async def test_request_identifier_is_persisted(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    execution = await build_execution(context)

    reservation = await context.repository.reserve_authorized(
        execution,
    )

    assert reservation.id == execution.request_id
    assert reservation.status == ReservationStatus.RESERVED

    record = await context.recovery.get_record(
        PROVIDER,
        execution.request_id,
    )

    assert record.reservation == reservation


async def test_authorized_dispatch_and_finalization(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    await verify_text(context)

    execution = await build_execution(
        context,
        mode=ExecutionMode.INFERENCE,
    )

    reserved = await context.repository.reserve_authorized(
        execution,
    )

    dispatched = await context.repository.dispatch_authorized(
        execution,
    )

    assert dispatched.id == reserved.id

    assert dispatched.status == ReservationStatus.DISPATCHED

    finalized = await context.repository.finalize(
        execution.request_id,
        80,
    )

    assert finalized.status == ReservationStatus.FINALIZED
    assert finalized.actual_tokens == 80
    assert finalized.accounted_tokens == 100


@pytest.mark.parametrize(
    "terminal_state",
    [
        "reserved",
        "dispatched",
        "cancelled",
        "finalized",
    ],
)
async def test_duplicate_identifier_is_rejected(
    authorization_context: AuthorizationContext,
    terminal_state: str,
) -> None:
    context = authorization_context

    execution = await build_execution(context)

    await context.repository.reserve_authorized(
        execution,
    )

    if terminal_state in (
        "dispatched",
        "finalized",
    ):
        await context.repository.dispatch_authorized(
            execution,
        )

    if terminal_state == "cancelled":
        await context.repository.cancel(
            execution.request_id,
        )

    elif terminal_state == "finalized":
        await context.repository.finalize(
            execution.request_id,
            50,
        )

    with pytest.raises(DuplicateExecutionError):
        await context.repository.reserve_authorized(
            execution,
        )

    records = await context.recovery.list_records(
        PROVIDER,
        None,
        100,
    )

    assert len(records) == 1


async def test_duplicate_with_changed_usage_is_rejected(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    execution = await build_execution(context)

    await context.repository.reserve_authorized(
        execution,
    )

    modified = replace(
        execution,
        usage=replace(
            execution.usage,
            estimated_tokens=200,
        ),
    )

    with pytest.raises(DuplicateExecutionError):
        await context.repository.reserve_authorized(
            modified,
        )


async def test_concurrent_reservations_share_identifier(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    execution = await build_execution(context)

    results = await asyncio.gather(
        context.repository.reserve_authorized(
            execution,
        ),
        context.repository.reserve_authorized(
            execution,
        ),
        return_exceptions=True,
    )

    assert sum(isinstance(result, UsageReservation) for result in results) == 1

    assert sum(isinstance(result, DuplicateExecutionError) for result in results) == 1

    records = await context.recovery.list_records(
        PROVIDER,
        None,
        100,
    )

    assert len(records) == 1


async def test_concurrent_dispatch_is_authorized_once(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    execution = await build_execution(context)

    await context.repository.reserve_authorized(
        execution,
    )

    results = await asyncio.gather(
        context.repository.dispatch_authorized(
            execution,
        ),
        context.repository.dispatch_authorized(
            execution,
        ),
        return_exceptions=True,
    )

    assert sum(isinstance(result, UsageReservation) for result in results) == 1

    assert sum(isinstance(result, ReservationConflict) for result in results) == 1


async def test_stale_catalog_prevents_reservation(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    execution = await build_execution(context)

    await context.admin.set_provider_enabled(
        provider_slug=PROVIDER,
        enabled=False,
    )

    with pytest.raises(
        ExecutionAuthorizationError,
        match="revision",
    ):
        await context.repository.reserve_authorized(
            execution,
        )


async def test_catalog_change_prevents_dispatch(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    execution = await build_execution(context)

    await context.repository.reserve_authorized(
        execution,
    )

    await context.admin.set_model_enabled(
        provider_slug=PROVIDER,
        external_id=MODEL,
        enabled=False,
    )

    with pytest.raises(
        ExecutionAuthorizationError,
        match="revision",
    ):
        await context.repository.dispatch_authorized(
            execution,
        )

    record = await context.recovery.get_record(
        PROVIDER,
        execution.request_id,
    )

    assert record.reservation.status == ReservationStatus.RESERVED


async def test_unverified_text_blocks_inference(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    execution = await build_execution(
        context,
        mode=ExecutionMode.INFERENCE,
    )

    with pytest.raises(
        ExecutionAuthorizationError,
        match="verified",
    ):
        await context.repository.reserve_authorized(
            execution,
        )


async def test_probe_does_not_require_verified_text(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    execution = await build_execution(
        context,
        mode=ExecutionMode.PROBE,
    )

    await context.repository.reserve_authorized(
        execution,
    )

    result = await context.repository.dispatch_authorized(
        execution,
    )

    assert result.status == ReservationStatus.DISPATCHED
    assert result.mode == ExecutionMode.PROBE


async def test_revocation_prevents_dispatch(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    await verify_text(context)

    execution = await build_execution(
        context,
        mode=ExecutionMode.INFERENCE,
    )

    await context.repository.reserve_authorized(
        execution,
    )

    await context.capabilities.append(
        PROVIDER,
        MODEL,
        EvidenceDecision(
            capability=ModelCapability.TEXT,
            kind=EvidenceKind.REVOCATION,
            reference="Simulated capability revocation",
            recorded_at=context.clock.now,
        ),
    )

    with pytest.raises(ExecutionAuthorizationError):
        await context.repository.dispatch_authorized(
            execution,
        )


async def test_latest_revocation_overrides_old_verification(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    await verify_text(context)

    await context.capabilities.append(
        PROVIDER,
        MODEL,
        EvidenceDecision(
            capability=ModelCapability.TEXT,
            kind=EvidenceKind.REVOCATION,
            reference="Simulated capability revocation",
            recorded_at=context.clock.now,
        ),
    )

    execution = await build_execution(
        context,
        mode=ExecutionMode.INFERENCE,
    )

    with pytest.raises(
        ExecutionAuthorizationError,
        match="verified",
    ):
        await context.repository.reserve_authorized(
            execution,
        )


async def test_expired_evidence_blocks_dispatch(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    await verify_text(
        context,
        expires_in=timedelta(seconds=10),
    )

    execution = await build_execution(
        context,
        mode=ExecutionMode.INFERENCE,
    )

    await context.repository.reserve_authorized(
        execution,
    )

    context.clock.advance(
        timedelta(seconds=10),
    )

    with pytest.raises(
        ExecutionAuthorizationError,
        match="verified",
    ):
        await context.repository.dispatch_authorized(
            execution,
        )

    record = await context.recovery.get_record(
        PROVIDER,
        execution.request_id,
    )

    assert record.reservation.status == ReservationStatus.RESERVED


async def test_attestation_cannot_replace_verification(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    await context.capabilities.append(
        PROVIDER,
        MODEL,
        EvidenceDecision(
            capability=ModelCapability.TEXT,
            kind=EvidenceKind.OPERATOR_ATTESTATION,
            reference="Simulated operator attestation",
            recorded_at=context.clock.now,
            observed_at=context.clock.now,
            expires_at=(context.clock.now + timedelta(minutes=5)),
        ),
    )

    execution = await build_execution(
        context,
        mode=ExecutionMode.INFERENCE,
    )

    with pytest.raises(ExecutionAuthorizationError):
        await context.repository.reserve_authorized(
            execution,
        )


async def test_modified_budget_cannot_be_dispatched(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    execution = await build_execution(context)

    await context.repository.reserve_authorized(
        execution,
    )

    modified = replace(
        execution,
        usage=replace(
            execution.usage,
            estimated_tokens=200,
        ),
    )

    with pytest.raises(
        ReservationConflict,
        match="match",
    ):
        await context.repository.dispatch_authorized(
            modified,
        )


async def test_modified_mode_cannot_be_dispatched(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    execution = await build_execution(context)

    await context.repository.reserve_authorized(
        execution,
    )

    modified = replace(
        execution,
        usage=replace(
            execution.usage,
            mode=ExecutionMode.INFERENCE,
        ),
    )

    with pytest.raises(
        ReservationConflict,
        match="match",
    ):
        await context.repository.dispatch_authorized(
            modified,
        )


async def test_expired_reservation_cannot_be_dispatched(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    execution = await build_execution(context)

    await context.repository.reserve_authorized(
        execution,
    )

    context.clock.advance(
        timedelta(minutes=1),
    )

    with pytest.raises(
        ReservationConflict,
        match="expired",
    ):
        await context.repository.dispatch_authorized(
            execution,
        )


async def test_economic_denial_blocks_authorized_reservation(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    await context.economics.configure_policy(
        provider_slug=PROVIDER,
        external_id=MODEL,
        group_slug=GROUP,
        operation=EconomicOperation.GENERATE_CONTENT,
        decision=PolicyDecision(
            classification=EconomicClassification.UNKNOWN,
            reference="Simulated economic revocation",
            expires_at=START + timedelta(days=1),
        ),
    )

    execution = await build_execution(context)

    with pytest.raises(EconomicPolicyDenied):
        await context.repository.reserve_authorized(
            execution,
        )


async def test_economic_change_prevents_dispatch(
    authorization_context: AuthorizationContext,
) -> None:
    context = authorization_context

    execution = await build_execution(context)

    await context.repository.reserve_authorized(
        execution,
    )

    await context.economics.configure_group(
        provider_slug=PROVIDER,
        group_slug=GROUP,
        limits=QuotaLimits(
            rpm=3,
            tpm=500,
            rpd=10,
        ),
    )

    with pytest.raises(ExecutionAuthorizationError):
        await context.repository.dispatch_authorized(
            execution,
        )


async def build_routed_execution(context: AuthorizationContext) -> AuthorizedExecution:
    await verify_text(context)
    now = context.clock.now
    await context.capabilities.append(
        PROVIDER,
        MODEL,
        EvidenceDecision(
            capability=ModelCapability.TOOL_CALLING,
            kind=EvidenceKind.TECHNICAL_PROBE,
            reference="Simulated additional capability",
            recorded_at=now,
            observed_at=now,
            expires_at=now + timedelta(seconds=30),
        ),
    )
    async with context.database.session() as session, session.begin():
        target = await context.targets.resolve(PROVIDER, MODEL)
        model = await session.get(AIModel, target.model.id)
        assert model is not None
        model.supported_operations = ["generateContent"]
        route = AIRoute(
            model_id=model.id,
            purpose=RoutePurpose.CONVERSATION.value,
            priority=1,
            enabled=True,
        )
        session.add(route)
        await session.flush()
        route_id = route.id
    execution = await build_execution(context, mode=ExecutionMode.INFERENCE)
    target = execution.target
    binding = RoutingAuthorization(
        candidate=RoutingCandidate(
            route_id=route_id,
            provider_id=target.provider.id,
            model_id=target.model.id,
            provider_slug=target.provider.slug,
            external_id=target.model.external_id,
            priority=1,
            catalog_revision=target.catalog_revision,
        ),
        purpose=RoutePurpose.CONVERSATION,
        required_capabilities=frozenset({ModelCapability.TEXT, ModelCapability.TOOL_CALLING}),
        estimate=TokenEstimate(input_tokens=50, output_tokens=50),
    )
    return replace(execution, routing=binding)


async def test_routed_authorization_success(authorization_context: AuthorizationContext) -> None:
    context = authorization_context
    execution = await build_routed_execution(context)
    await context.repository.reserve_authorized(execution)
    result = await context.repository.dispatch_authorized(execution)
    assert result.status == ReservationStatus.DISPATCHED
    await context.repository.finalize(result.id, 10)


@pytest.mark.parametrize("stage", ["reserve", "dispatch"])
@pytest.mark.parametrize("change", ["disabled", "priority", "deleted", "purpose", "expired"])
async def test_routed_authorization_rechecks_selection(
    authorization_context: AuthorizationContext, stage: str, change: str
) -> None:
    context = authorization_context
    execution = await build_routed_execution(context)
    routing = execution.routing
    assert routing is not None
    if stage == "dispatch":
        await context.repository.reserve_authorized(execution)
    if change == "expired":
        context.clock.advance(timedelta(seconds=30))
    else:
        async with context.database.session() as session, session.begin():
            route = await session.get(AIRoute, routing.candidate.route_id)
            assert route is not None
            match change:
                case "disabled":
                    route.enabled = False
                case "priority":
                    route.priority = 2
                case "deleted":
                    await session.delete(route)
                case "purpose":
                    route.purpose = RoutePurpose.REASONING.value
                case _:
                    raise AssertionError("Unexpected test change.")
    with pytest.raises(ExecutionAuthorizationError):
        if stage == "reserve":
            await context.repository.reserve_authorized(execution)
        else:
            await context.repository.dispatch_authorized(execution)
    if stage == "dispatch":
        record = await context.recovery.get_record(PROVIDER, execution.request_id)
        assert record.reservation.status == ReservationStatus.RESERVED
        await context.repository.cancel(execution.request_id)
