import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
    PreparedTextExecution,
)
from vaguito.modules.ai.domain.capabilities import EvidenceDecision, EvidenceKind
from vaguito.modules.ai.domain.economics import (
    EconomicClassification,
    EconomicOperation,
    PolicyDecision,
    QuotaLimits,
    ReservationStatus,
)
from vaguito.modules.ai.domain.enums import ModelCapability
from vaguito.modules.ai.domain.fallback_execution import FallbackStoppedError
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    FinishReason,
    TextGenerationRequest,
    TextGenerationResponse,
    TokenEstimate,
    TokenUsage,
)
from vaguito.modules.ai.domain.provider_errors import CredentialNotFoundError
from vaguito.modules.ai.infrastructure.fallback_composition import build_fallback_gateway
from vaguito.modules.ai.infrastructure.fallback_settings import FallbackSettings
from vaguito.modules.ai.infrastructure.models import AIModel, AIProvider, AIRoute
from vaguito.modules.ai.infrastructure.models.economics import AIUsageReservation
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    SQLAlchemyCapabilityRepository,
)
from vaguito.modules.ai.infrastructure.repositories.economics import SQLAlchemyEconomicRepository
from vaguito.modules.ai.infrastructure.routing_settings import RoutingSettings
from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.application.context_builder import ContextBuilder
from vaguito.modules.conversation.application.turn_service import ConversationService
from vaguito.modules.conversation.domain.context_window import ContextLimits, ContextWindow
from vaguito.modules.conversation.domain.entities import Conversation
from vaguito.modules.conversation.domain.enums import ConversationRole
from vaguito.modules.conversation.domain.exceptions import (
    ConversationConflictError,
    ConversationValidationError,
)
from vaguito.modules.conversation.domain.turns import (
    GeneratedReply,
    GenerationRejectedError,
    Turn,
    TurnCommand,
    TurnStatus,
)
from vaguito.modules.conversation.infrastructure.repository import SQLAlchemyConversationRepository
from vaguito.modules.conversation.infrastructure.turn_composition import build_conversation_service
from vaguito.modules.conversation.infrastructure.turn_repository import SQLAlchemyTurnRepository
from vaguito.modules.conversation.infrastructure.turn_settings import ConversationSettings

NOW = datetime(2026, 12, 16, 12, tzinfo=UTC)


@pytest.fixture
async def turn_database(migrated_database: None) -> AsyncIterator[Database]:
    database = Database(get_settings().database_url)
    try:
        yield database
    finally:
        await database.close()


class LocalEstimator:
    def estimate(self, target: ExecutionTarget, request: TextGenerationRequest) -> TokenEstimate:
        return TokenEstimate(input_tokens=10, output_tokens=request.max_output_tokens)


class LocalAdapter:
    adapter = "test"

    def __init__(self, scenario: str) -> None:
        self.scenario = scenario
        self.preparations: dict[str, int] = {}
        self.requests: list[TextGenerationRequest] = []
        self.models: list[str] = []

    def prepare(
        self, target: ExecutionTarget, request: TextGenerationRequest
    ) -> PreparedTextExecution:
        name = target.model.external_id
        count = self.preparations.get(name, 0) + 1
        self.preparations[name] = count
        if self.scenario == "fallback" and name == "first" and count > 1:
            raise CredentialNotFoundError("simulated credential loss")

        async def execute() -> TextGenerationResponse:
            return await self.generate(target, request)

        return execute

    async def generate(
        self, target: ExecutionTarget, request: TextGenerationRequest
    ) -> TextGenerationResponse:
        self.requests.append(request)
        self.models.append(target.model.external_id)
        if self.scenario == "timeout":
            raise TimeoutError("simulated timeout")
        return TextGenerationResponse(
            text="respuesta", finish_reason=FinishReason.STOP, usage=TokenUsage(total_tokens=5)
        )


async def seed(database: Database, scenario: str) -> None:
    async with database.session() as session:
        provider = AIProvider(slug="test", display_name="Test", adapter="test", enabled=True)
        session.add(provider)
        await session.flush()
        for priority, name in enumerate(("first", "second")):
            model = AIModel(
                provider_id=provider.id, external_id=name, display_name=name,
                enabled=True, available=True, supported_operations=["generateContent"],
            )
            session.add(model)
            await session.flush()
            session.add(AIRoute(
                purpose="conversation", model_id=model.id, priority=priority,
                enabled=scenario != "empty",
            ))
        await session.commit()
    economics = SQLAlchemyEconomicRepository(database, clock=lambda: NOW)
    await economics.configure_group("test", "shared", QuotaLimits(rpm=10, tpm=5000, rpd=10), False)
    for name in ("first", "second"):
        await SQLAlchemyCapabilityRepository(database).append(
            "test", name, EvidenceDecision(
                capability=ModelCapability.TEXT, kind=EvidenceKind.TECHNICAL_PROBE,
                reference="local evidence", recorded_at=NOW, observed_at=NOW,
                expires_at=NOW + timedelta(hours=1),
            ),
        )
        await economics.configure_policy(
            "test", name, "shared", EconomicOperation.GENERATE_CONTENT,
            PolicyDecision(
                classification=EconomicClassification.FREE_CONFIRMED,
                reference="local test policy", expires_at=NOW + timedelta(hours=1),
                allow_inference=True,
            ),
        )


@pytest.mark.parametrize("scenario", ["success", "fallback", "timeout", "empty"])
async def test_turn_uses_governed_fallback(turn_database: Database, scenario: str) -> None:
    database = turn_database
    await seed(database, scenario)
    adapter = LocalAdapter(scenario)
    registry = ExecutionRegistry(require_preflight=True)
    registry.register_text(adapter, prepare=adapter.prepare)
    gateway = build_fallback_gateway(
        database, registry=registry, estimator=LocalEstimator(),
        settings=RoutingSettings(ai_routing_max_candidates=10),
        fallback_settings=FallbackSettings(ai_fallback_max_attempts=2),
        clock=lambda: NOW, timeout_seconds=5,
    )
    service = build_conversation_service(
        database, gateway=gateway, conversation_settings=ConversationSettings(
            conversation_max_messages=3, conversation_max_output_tokens=10,
        ),
        token_settings=TokenEstimationSettings(), clock=lambda: NOW,
    )
    conversation = await service.create(system_instruction="Instrucción")
    command = TurnCommand(
        request_id=uuid4(), conversation_id=conversation.id, content="hola"
    )
    repository = SQLAlchemyConversationRepository(database, max_page_size=10)
    if scenario == "empty":
        with pytest.raises(GenerationRejectedError):
            await service.submit(command)
        assert (await service.get_turn(command.request_id)).status == TurnStatus.FAILED
        assert not adapter.requests
    elif scenario == "timeout":
        with pytest.raises(FallbackStoppedError):
            await service.submit(command)
        assert (await service.get_turn(command.request_id)).status == TurnStatus.PENDING
        assert len(adapter.requests) == 1
    else:
        result = await service.submit(command)
        assert result.turn.status == TurnStatus.COMPLETED
        assert result.assistant.execution_id == command.request_id
        assert result.turn.assistant_message_id == result.assistant.id
        assert result.assistant.content == "respuesta"
        assert adapter.models == ["second" if scenario == "fallback" else "first"]
        assert adapter.requests[0].system_instruction == "Instrucción"
        assert adapter.requests[0].max_output_tokens == 10
        assert [message.content for message in adapter.requests[0].messages] == ["hola"]
        next_result = await service.submit(TurnCommand(
            request_id=uuid4(), conversation_id=conversation.id, content="seguimos"
        ))
        assert next_result.turn.status == TurnStatus.COMPLETED
        assert [message.content for message in adapter.requests[-1].messages] == [
            "hola", "respuesta", "seguimos",
        ]
        assert (await repository.get(conversation.id)).message_count == 4

    before = await repository.get(conversation.id)
    calls = len(adapter.requests)
    with pytest.raises(ConversationConflictError):
        await service.submit(command)
    assert await repository.get(conversation.id) == before
    assert len(adapter.requests) == calls
    async with database.session() as session:
        ledger = await session.get(AIUsageReservation, command.request_id)
        if scenario == "empty":
            assert ledger is None
        else:
            assert ledger is not None
            assert ledger.status == ReservationStatus.FINALIZED.value
            assert ledger.actual_tokens == (None if scenario == "timeout" else 5)


async def claim(
    database: Database, previous: Conversation, request_id: UUID,
) -> tuple[Conversation, Turn]:
    current, user = previous.append(role=ConversationRole.USER, content="hola", now=NOW)
    turn = Turn(
        id=request_id, conversation_id=previous.id, user_message_id=user.id,
        created_at=NOW, updated_at=NOW,
    )
    await SQLAlchemyTurnRepository(database).begin(
        previous=previous, updated=current, user=user, turn=turn,
    )
    return current, turn


async def test_pending_blocks_other_mutations(turn_database: Database) -> None:
    database = turn_database
    conversations = SQLAlchemyConversationRepository(database, max_page_size=10)
    turns = SQLAlchemyTurnRepository(database)
    previous = Conversation.create(now=NOW)
    await conversations.create(previous)
    current, turn = await claim(database, previous, uuid4())

    with pytest.raises(ConversationConflictError):
        await claim(database, current, uuid4())
    with pytest.raises(ConversationConflictError):
        await conversations.archive(previous=current, updated=current.archive(now=NOW))

    updated, assistant = current.append(
        role=ConversationRole.ASSISTANT, content="fake", now=NOW, execution_id=turn.id,
    )
    with pytest.raises(ConversationConflictError):
        await conversations.append_message(previous=current, updated=updated, message=assistant)
    with pytest.raises(ConversationConflictError):
        await turns.complete(
            previous=current, updated=updated, assistant=assistant, turn=turn, actual_tokens=5,
        )
    assert await turns.get(turn.id) == turn
    assert await conversations.get(current.id) == current

    failed = await turns.fail(turn=turn, now=NOW)
    assert failed.status == TurnStatus.FAILED
    with pytest.raises(ConversationConflictError):
        await turns.fail(turn=turn, now=NOW)
    new, _ = await claim(database, current, uuid4())
    assert new.message_count == 2


async def test_concurrent_claim_is_unique(turn_database: Database) -> None:
    conversations = SQLAlchemyConversationRepository(turn_database, max_page_size=10)
    previous = Conversation.create(now=NOW)
    await conversations.create(previous)

    async def contender() -> bool:
        try:
            await claim(turn_database, previous, uuid4())
        except ConversationConflictError:
            return False
        return True

    assert sorted(await asyncio.gather(contender(), contender())) == [False, True]
    assert (await conversations.get(previous.id)).message_count == 1


class UnexpectedGenerator:
    def __init__(self, scenario: str) -> None:
        self.scenario = scenario
        self.calls = 0

    async def generate(self, *, turn_id: UUID, context: ContextWindow) -> GeneratedReply:
        self.calls += 1
        if self.scenario == "cancel":
            raise asyncio.CancelledError
        if self.scenario == "uncertain":
            raise RuntimeError("unexpected failure")
        return GeneratedReply(content="unverified", actual_tokens=5)


@pytest.mark.parametrize("scenario", ["cancel", "uncertain", "no_ledger", "oversize"])
async def test_unverified_turn_never_appends_assistant(
    turn_database: Database, scenario: str,
) -> None:
    database = turn_database
    conversations = SQLAlchemyConversationRepository(database, max_page_size=10)
    turns = SQLAlchemyTurnRepository(database)
    generator = UnexpectedGenerator(scenario)
    service = ConversationService(
        conversations=conversations, turns=turns, generator=generator, clock=lambda: NOW,
        context_builder=ContextBuilder(
            repository=conversations, limits=ContextLimits(
                max_messages=3, max_message_bytes=8, max_system_instruction_bytes=8,
                max_total_content_bytes=16,
            ),
        ),
    )
    conversation = await service.create()
    command = TurnCommand(
        request_id=uuid4(), conversation_id=conversation.id,
        content="too long for limit" if scenario == "oversize" else "hola",
    )
    expected = {
        "cancel": asyncio.CancelledError,
        "uncertain": RuntimeError,
        "no_ledger": ConversationConflictError,
        "oversize": ConversationValidationError,
    }[scenario]
    with pytest.raises(expected):
        await service.submit(command)
    assert generator.calls == (0 if scenario == "oversize" else 1)
    status = TurnStatus.FAILED if scenario == "oversize" else TurnStatus.PENDING
    assert (await service.get_turn(command.request_id)).status == status
    assert (await conversations.get(conversation.id)).message_count == 1
    async with database.session() as session:
        assert not (await session.scalars(select(AIUsageReservation))).all()


async def test_request_id_cannot_be_reused_across_conversations(turn_database: Database) -> None:
    conversations = SQLAlchemyConversationRepository(turn_database, max_page_size=10)
    first = Conversation.create(now=NOW)
    second = Conversation.create(now=NOW)
    await conversations.create(first)
    await conversations.create(second)
    request_id = uuid4()
    _, turn = await claim(turn_database, first, request_id)
    await SQLAlchemyTurnRepository(turn_database).fail(turn=turn, now=NOW)

    with pytest.raises(ConversationConflictError):
        await claim(turn_database, second, request_id)
    assert await conversations.get(second.id) == second
