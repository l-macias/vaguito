import asyncio
from collections.abc import AsyncGenerator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.economic_governance import (
    EconomicGovernanceService,
)
from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
)
from vaguito.modules.ai.application.inference_gateway import (
    InferenceGateway,
)
from vaguito.modules.ai.domain.authorized_execution import (
    DuplicateExecutionError,
)
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    EconomicPolicyDenied,
    PolicyDecision,
    QuotaExceeded,
    QuotaLimits,
    ReservationStatus,
)
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
    ExecutionResponseError,
    ExecutionTimeoutError,
)
from vaguito.modules.ai.domain.inference import (
    MessageRole,
    TextExecutionCommand,
    TextExecutionResult,
    TextGenerationRequest,
    TextMessage,
)
from vaguito.modules.ai.domain.provider_errors import (
    CredentialNotFoundError,
    ProviderRateLimitError,
)
from vaguito.modules.ai.domain.token_estimation import (
    EstimationProfile,
    RequestLimits,
)
from vaguito.modules.ai.infrastructure.composition import (
    build_catalog_admin,
    build_economic_governance,
)
from vaguito.modules.ai.infrastructure.execution_composition import (
    build_configured_inference_gateway,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_adapter import (
    GeminiTextAdapter,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import (
    GeminiAPIVersion,
    GeminiTextProfile,
    GeminiTextProfileRegistry,
    GeminiThinkingLevel,
    GeminiThinkingMode,
)
from vaguito.modules.ai.infrastructure.repositories.recovery import (
    SQLAlchemyReservationRecoveryRepository,
)
from vaguito.modules.ai.infrastructure.token_estimation_settings import (
    TokenEstimationSettings,
)

PROVIDER = "gemini-integration-provider"
MODEL = "models/integration-model"
GROUP = "integration-quota"

GEMINI_PROFILE = GeminiTextProfile(
    provider_slug=PROVIDER,
    external_id=MODEL,
    api_version=GeminiAPIVersion.V1BETA,
    max_generation_tokens=128,
    thinking_mode=GeminiThinkingMode.LEVEL,
    thinking_level=GeminiThinkingLevel.MINIMAL,
)

ESTIMATION_PROFILE = EstimationProfile(
    provider_slug=PROVIDER,
    adapter="gemini",
    external_id=MODEL,
    request_overhead_tokens=32,
    message_overhead_tokens=16,
    system_overhead_tokens=8,
    safety_factor_percent=125,
    additional_output_tokens=64,
)

REQUEST_LIMITS = RequestLimits(
    max_messages=8,
    max_message_bytes=128,
    max_system_instruction_bytes=128,
    max_total_content_bytes=256,
    max_output_tokens=256,
)


class TestCredentialResolver:
    __test__ = False

    def __init__(self) -> None:
        self.calls = 0
        self.missing = False

    def resolve(
        self,
        reference: str,
    ) -> str:
        self.calls += 1

        if self.missing:
            raise CredentialNotFoundError("Test credential is unavailable.")

        return "simulated-integration-key"


class SimulatedGeminiHTTP:
    def __init__(
        self,
        *,
        recovery: SQLAlchemyReservationRecoveryRepository,
        request_id: UUID,
    ) -> None:
        self.recovery = recovery
        self.request_id = request_id

        self.calls = 0
        self.status_code = 200
        self.actual_tokens: int | None = 50

        self.raise_timeout = False
        self.invalid_json = False

        self.observed_statuses: list[ReservationStatus] = []

    def build(self) -> httpx.AsyncBaseTransport:
        return httpx.MockTransport(
            self.handle,
        )

    async def handle(
        self,
        request: httpx.Request,
    ) -> httpx.Response:
        self.calls += 1

        record = await self.recovery.get_record(
            PROVIDER,
            self.request_id,
        )

        self.observed_statuses.append(
            record.reservation.status,
        )

        assert record.reservation.status == ReservationStatus.DISPATCHED

        assert request.method == "POST"

        assert request.url.host == "generativelanguage.googleapis.com"

        assert request.headers["x-goog-api-key"] == "simulated-integration-key"

        if self.raise_timeout:
            raise httpx.ReadTimeout(
                "Simulated timeout",
                request=request,
            )

        if self.status_code != 200:
            return httpx.Response(
                self.status_code,
                json={
                    "error": {
                        "message": "Simulated HTTP failure",
                    },
                },
            )

        if self.invalid_json:
            return httpx.Response(
                200,
                headers={
                    "Content-Type": "application/json",
                },
                content=b"invalid-json",
            )

        payload: dict[str, object] = {
            "candidates": [
                {
                    "content": {
                        "role": "model",
                        "parts": [
                            {"text": "Hello from Vaguito"},
                        ],
                    },
                    "finishReason": "STOP",
                },
            ],
        }

        if self.actual_tokens is not None:
            payload["usageMetadata"] = {
                "totalTokenCount": self.actual_tokens,
            }

        return httpx.Response(
            200,
            json=payload,
        )


@dataclass(frozen=True, slots=True)
class GeminiIntegrationContext:
    database: Database
    gateway: InferenceGateway
    economics: EconomicGovernanceService
    recovery: SQLAlchemyReservationRecoveryRepository
    credentials: TestCredentialResolver
    transport: SimulatedGeminiHTTP
    command: TextExecutionCommand


@pytest.fixture
async def gemini_context(
    migrated_database: None,
) -> AsyncGenerator[GeminiIntegrationContext, None]:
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
            display_name="Gemini Integration Provider",
            adapter="gemini",
            credential_ref="VAGUITO_SECRET_TEST",
        )

        await admin.register_model(
            provider_slug=PROVIDER,
            external_id=MODEL,
            display_name="Gemini Integration Model",
        )

        economics = build_economic_governance(
            database,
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
                reference="Simulated integration authorization",
                expires_at=(datetime.now(UTC) + timedelta(days=1)),
                allow_probe=True,
            ),
        )

        recovery = SQLAlchemyReservationRecoveryRepository(
            database,
        )

        command = TextExecutionCommand(
            request_id=uuid4(),
            provider_slug=PROVIDER,
            external_id=MODEL,
            request=TextGenerationRequest(
                messages=(
                    TextMessage(
                        role=MessageRole.USER,
                        content="Hello",
                    ),
                ),
                max_output_tokens=32,
            ),
        )

        credentials = TestCredentialResolver()

        transport = SimulatedGeminiHTTP(
            recovery=recovery,
            request_id=command.request_id,
        )

        adapter = GeminiTextAdapter(
            credentials=credentials,
            profiles=GeminiTextProfileRegistry(
                (GEMINI_PROFILE,),
            ),
            timeout_seconds=5.0,
            max_response_bytes=4096,
            transport_factory=transport.build,
        )

        registry = ExecutionRegistry(
            require_preflight=True,
        )

        registry.register_text(
            adapter,
            prepare=adapter.prepare,
        )

        gateway = build_configured_inference_gateway(
            database,
            registry=registry,
            token_settings=TokenEstimationSettings(
                ai_token_request_limits=REQUEST_LIMITS,
                ai_token_profiles=(ESTIMATION_PROFILE,),
            ),
            timeout_seconds=5.0,
        )

        yield GeminiIntegrationContext(
            database=database,
            gateway=gateway,
            economics=economics,
            recovery=recovery,
            credentials=credentials,
            transport=transport,
            command=command,
        )

    finally:
        await database.close()


async def assert_no_execution(
    context: GeminiIntegrationContext,
) -> None:
    assert context.transport.calls == 0

    records = await context.recovery.list_records(
        PROVIDER,
        None,
        100,
    )

    assert records == []

    groups = await context.economics.list_groups(
        PROVIDER,
    )

    assert len(groups) == 1
    assert groups[0].blocked is False


async def assert_unknown_usage(
    context: GeminiIntegrationContext,
) -> None:
    assert context.transport.calls == 1

    record = await context.recovery.get_record(
        PROVIDER,
        context.command.request_id,
    )

    reservation = record.reservation

    assert reservation.status == ReservationStatus.FINALIZED
    assert reservation.actual_tokens is None
    assert reservation.reserved_tokens == 163
    assert reservation.accounted_tokens == 163

    groups = await context.economics.list_groups(
        PROVIDER,
    )

    assert groups[0].blocked is True


async def test_full_gemini_execution(
    gemini_context: GeminiIntegrationContext,
) -> None:
    context = gemini_context

    result = await context.gateway.probe_text(
        context.command,
    )

    assert result.response.text == "Hello from Vaguito"
    assert result.request_id == context.command.request_id

    assert context.transport.calls == 1
    assert context.credentials.calls == 1

    assert context.transport.observed_statuses == [
        ReservationStatus.DISPATCHED,
    ]

    assert result.reservation.status == ReservationStatus.FINALIZED

    assert result.reservation.reserved_tokens == 163
    assert result.reservation.actual_tokens == 50
    assert result.reservation.accounted_tokens == 163

    record = await context.recovery.get_record(
        PROVIDER,
        context.command.request_id,
    )

    assert record.reservation == result.reservation


async def test_missing_credential_creates_no_reservation(
    gemini_context: GeminiIntegrationContext,
) -> None:
    context = gemini_context
    context.credentials.missing = True

    with pytest.raises(CredentialNotFoundError):
        await context.gateway.probe_text(
            context.command,
        )

    await assert_no_execution(context)


async def test_invalid_profile_budget_creates_no_reservation(
    gemini_context: GeminiIntegrationContext,
) -> None:
    context = gemini_context

    command = replace(
        context.command,
        request=replace(
            context.command.request,
            max_output_tokens=129,
        ),
    )

    with pytest.raises(
        ExecutionConfigurationError,
        match="generation",
    ):
        await context.gateway.probe_text(
            command,
        )

    await assert_no_execution(context)

    assert context.credentials.calls == 0


async def test_quota_denial_prevents_http_execution(
    gemini_context: GeminiIntegrationContext,
) -> None:
    context = gemini_context

    await context.economics.configure_group(
        provider_slug=PROVIDER,
        group_slug=GROUP,
        limits=QuotaLimits(
            rpm=5,
            tpm=150,
            rpd=20,
        ),
    )

    with pytest.raises(QuotaExceeded):
        await context.gateway.probe_text(
            context.command,
        )

    await assert_no_execution(context)


async def test_duplicate_request_does_not_repeat_http(
    gemini_context: GeminiIntegrationContext,
) -> None:
    context = gemini_context

    original = await context.gateway.probe_text(
        context.command,
    )

    with pytest.raises(DuplicateExecutionError):
        await context.gateway.probe_text(
            context.command,
        )

    assert context.transport.calls == 1

    record = await context.recovery.get_record(
        PROVIDER,
        context.command.request_id,
    )

    assert record.reservation == original.reservation


async def test_concurrent_duplicates_send_one_http_request(
    gemini_context: GeminiIntegrationContext,
) -> None:
    context = gemini_context

    results = await asyncio.gather(
        context.gateway.probe_text(
            context.command,
        ),
        context.gateway.probe_text(
            context.command,
        ),
        return_exceptions=True,
    )

    assert sum(isinstance(result, TextExecutionResult) for result in results) == 1

    assert sum(isinstance(result, DuplicateExecutionError) for result in results) == 1

    assert context.transport.calls == 1

    records = await context.recovery.list_records(
        PROVIDER,
        None,
        100,
    )

    assert len(records) == 1

    assert records[0].reservation.status == ReservationStatus.FINALIZED


async def test_http_rate_limit_blocks_group(
    gemini_context: GeminiIntegrationContext,
) -> None:
    context = gemini_context

    context.transport.status_code = 429

    with pytest.raises(ProviderRateLimitError):
        await context.gateway.probe_text(
            context.command,
        )

    await assert_unknown_usage(context)


async def test_http_timeout_blocks_group(
    gemini_context: GeminiIntegrationContext,
) -> None:
    context = gemini_context

    context.transport.raise_timeout = True

    with pytest.raises(ExecutionTimeoutError):
        await context.gateway.probe_text(
            context.command,
        )

    await assert_unknown_usage(context)


async def test_invalid_http_response_blocks_group(
    gemini_context: GeminiIntegrationContext,
) -> None:
    context = gemini_context

    context.transport.invalid_json = True

    with pytest.raises(ExecutionResponseError):
        await context.gateway.probe_text(
            context.command,
        )

    await assert_unknown_usage(context)


async def test_missing_usage_blocks_group(
    gemini_context: GeminiIntegrationContext,
) -> None:
    context = gemini_context

    context.transport.actual_tokens = None

    with pytest.raises(ExecutionResponseError):
        await context.gateway.probe_text(
            context.command,
        )

    await assert_unknown_usage(context)

    new_command = replace(
        context.command,
        request_id=uuid4(),
    )

    with pytest.raises(EconomicPolicyDenied):
        await context.gateway.probe_text(
            new_command,
        )

    assert context.transport.calls == 1


async def test_usage_overrun_is_persisted_and_blocks_group(
    gemini_context: GeminiIntegrationContext,
) -> None:
    context = gemini_context

    context.transport.actual_tokens = 200

    result = await context.gateway.probe_text(
        context.command,
    )

    assert result.reservation.reserved_tokens == 163
    assert result.reservation.actual_tokens == 200
    assert result.reservation.accounted_tokens == 200

    assert result.reservation.status == ReservationStatus.FINALIZED

    groups = await context.economics.list_groups(
        PROVIDER,
    )

    assert groups[0].blocked is True
    assert context.transport.calls == 1
