import asyncio
import json
import sys
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from io import StringIO
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from vaguito.cli.chat import Chat
from vaguito.cli.conversation import build_parser, execute
from vaguito.cli.natural import console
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
    ReservationConflict,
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
from vaguito.modules.ai.domain.recovery import RecoveryCommand
from vaguito.modules.ai.infrastructure.fallback_composition import build_fallback_gateway
from vaguito.modules.ai.infrastructure.fallback_settings import FallbackSettings
from vaguito.modules.ai.infrastructure.models import AIModel, AIProvider, AIRoute
from vaguito.modules.ai.infrastructure.models.economics import AIUsageReservation
from vaguito.modules.ai.infrastructure.repositories.capabilities import (
    SQLAlchemyCapabilityRepository,
)
from vaguito.modules.ai.infrastructure.repositories.economics import SQLAlchemyEconomicRepository
from vaguito.modules.ai.infrastructure.repositories.recovery import (
    SQLAlchemyReservationRecoveryRepository,
)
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
from vaguito.modules.conversation.domain.recovery import Evidence, RecoveryBlocked, ResolveTurn
from vaguito.modules.conversation.domain.turns import (
    GeneratedReply,
    GenerationRejectedError,
    Turn,
    TurnCommand,
    TurnStatus,
)
from vaguito.modules.conversation.infrastructure.recovery import SQLAlchemyTurnRecovery
from vaguito.modules.conversation.infrastructure.repository import SQLAlchemyConversationRepository
from vaguito.modules.conversation.infrastructure.turn_composition import build_conversation_service
from vaguito.modules.conversation.infrastructure.turn_models import TurnResolutionRecord
from vaguito.modules.conversation.infrastructure.turn_repository import SQLAlchemyTurnRepository
from vaguito.modules.conversation.infrastructure.turn_settings import ConversationSettings
from vaguito.modules.memory.application.adaptive import AdaptiveMemory
from vaguito.modules.memory.application.dialogue import GUIDANCE
from vaguito.modules.memory.application.semantic import SemanticMemory
from vaguito.modules.memory.application.service import MemoryService
from vaguito.modules.memory.domain.entry import MemoryConflict, MemoryProblem
from vaguito.modules.memory.domain.semantic import INSTRUCTION
from vaguito.modules.memory.infrastructure.interpreter import GovernedInterpreter
from vaguito.modules.memory.infrastructure.repository import SQLAlchemyMemoryRepository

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
        self.answer = "respuesta"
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
            text=self.answer, finish_reason=FinishReason.STOP, usage=TokenUsage(total_tokens=5)
        )


async def seed(database: Database, scenario: str) -> None:
    async with database.session() as session:
        provider = AIProvider(slug="test", display_name="Test", adapter="test", enabled=True)
        session.add(provider)
        await session.flush()
        for priority, name in enumerate(("first", "second")):
            model = AIModel(
                provider_id=provider.id,
                external_id=name,
                display_name=name,
                enabled=True,
                available=True,
                supported_operations=["generateContent"],
            )
            session.add(model)
            await session.flush()
            session.add(
                AIRoute(
                    purpose="conversation",
                    model_id=model.id,
                    priority=priority,
                    enabled=scenario != "empty",
                )
            )
        await session.commit()
    economics = SQLAlchemyEconomicRepository(database, clock=lambda: NOW)
    await economics.configure_group("test", "shared", QuotaLimits(rpm=10, tpm=5000, rpd=10), False)
    for name in ("first", "second"):
        await SQLAlchemyCapabilityRepository(database).append(
            "test",
            name,
            EvidenceDecision(
                capability=ModelCapability.TEXT,
                kind=EvidenceKind.TECHNICAL_PROBE,
                reference="local evidence",
                recorded_at=NOW,
                observed_at=NOW,
                expires_at=NOW + timedelta(hours=1),
            ),
        )
        await economics.configure_policy(
            "test",
            name,
            "shared",
            EconomicOperation.GENERATE_CONTENT,
            PolicyDecision(
                classification=EconomicClassification.FREE_CONFIRMED,
                reference="local test policy",
                expires_at=NOW + timedelta(hours=1),
                allow_inference=True,
            ),
        )


async def local_service(
    database: Database, scenario: str
) -> tuple[ConversationService, LocalAdapter]:
    await seed(database, scenario)
    adapter = LocalAdapter(scenario)
    registry = ExecutionRegistry(require_preflight=True)
    registry.register_text(adapter, prepare=adapter.prepare)
    gateway = build_fallback_gateway(
        database,
        registry=registry,
        estimator=LocalEstimator(),
        settings=RoutingSettings(ai_routing_max_candidates=10),
        fallback_settings=FallbackSettings(ai_fallback_max_attempts=2),
        clock=lambda: NOW,
        timeout_seconds=5,
    )
    service = build_conversation_service(
        database,
        gateway=gateway,
        conversation_settings=ConversationSettings(
            conversation_max_messages=3,
            conversation_max_output_tokens=10,
        ),
        token_settings=TokenEstimationSettings(),
        clock=lambda: NOW,
    )
    return service, adapter


@pytest.mark.parametrize("scenario", ["success", "fallback", "timeout", "empty"])
async def test_turn_uses_governed_fallback(turn_database: Database, scenario: str) -> None:
    database = turn_database
    service, adapter = await local_service(database, scenario)
    conversation = await service.create(system_instruction="Instrucción")
    command = TurnCommand(request_id=uuid4(), conversation_id=conversation.id, content="hola")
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
        next_result = await service.submit(
            TurnCommand(request_id=uuid4(), conversation_id=conversation.id, content="seguimos")
        )
        assert next_result.turn.status == TurnStatus.COMPLETED
        assert [message.content for message in adapter.requests[-1].messages] == [
            "hola",
            "respuesta",
            "seguimos",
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
    database: Database,
    previous: Conversation,
    request_id: UUID,
) -> tuple[Conversation, Turn]:
    current, user = previous.append(role=ConversationRole.USER, content="hola", now=NOW)
    turn = Turn(
        id=request_id,
        conversation_id=previous.id,
        user_message_id=user.id,
        created_at=NOW,
        updated_at=NOW,
    )
    await SQLAlchemyTurnRepository(database).begin(
        previous=previous,
        updated=current,
        user=user,
        turn=turn,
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
        role=ConversationRole.ASSISTANT,
        content="fake",
        now=NOW,
        execution_id=turn.id,
    )
    with pytest.raises(ConversationConflictError):
        await conversations.append_message(previous=current, updated=updated, message=assistant)
    with pytest.raises(ConversationConflictError):
        await turns.complete(
            previous=current,
            updated=updated,
            assistant=assistant,
            turn=turn,
            actual_tokens=5,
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
    turn_database: Database,
    scenario: str,
) -> None:
    database = turn_database
    conversations = SQLAlchemyConversationRepository(database, max_page_size=10)
    turns = SQLAlchemyTurnRepository(database)
    generator = UnexpectedGenerator(scenario)
    service = ConversationService(
        conversations=conversations,
        turns=turns,
        generator=generator,
        clock=lambda: NOW,
        context_builder=ContextBuilder(
            repository=conversations,
            limits=ContextLimits(
                max_messages=3,
                max_message_bytes=8,
                max_system_instruction_bytes=8,
                max_total_content_bytes=16,
            ),
        ),
    )
    conversation = await service.create()
    command = TurnCommand(
        request_id=uuid4(),
        conversation_id=conversation.id,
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


def resolution(identity: UUID, expected: Evidence = Evidence.ABSENT) -> ResolveTurn:
    return ResolveTurn(turn_id=identity, expected=expected, confirm_offline=True)


LATER = NOW + timedelta(minutes=10)


async def test_active_then_cancelled_and_concurrent_resolution(turn_database: Database) -> None:
    entered = asyncio.Event()

    class Paused:
        async def generate(self, *, turn_id: UUID, context: ContextWindow) -> GeneratedReply:
            entered.set()
            await asyncio.Event().wait()
            raise AssertionError

    db = turn_database
    conversations = SQLAlchemyConversationRepository(db, max_page_size=3)
    service = ConversationService(
        conversations=conversations,
        turns=SQLAlchemyTurnRepository(db),
        clock=lambda: NOW,
        generator=Paused(),
        context_builder=ContextBuilder(
            repository=conversations,
            limits=ContextLimits(
                max_messages=3,
                max_message_bytes=32,
                max_system_instruction_bytes=32,
                max_total_content_bytes=64,
            ),
        ),
    )
    initial = await service.create()
    identity = uuid4()
    command = TurnCommand(request_id=identity, conversation_id=initial.id, content="hola")
    task = asyncio.create_task(service.submit(command))
    recovery = SQLAlchemyTurnRecovery(db, clock=lambda: LATER)
    try:
        await asyncio.wait_for(entered.wait(), timeout=5)
        assert (await recovery.pending(1))[0].evidence == Evidence.ABSENT
        with pytest.raises(RecoveryBlocked, match="activa"):
            await recovery.resolve(resolution(identity))
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    with pytest.raises(RecoveryBlocked, match="mínima"):
        await SQLAlchemyTurnRecovery(db, clock=lambda: NOW).resolve(resolution(identity))
    with pytest.raises(RecoveryBlocked, match="cambió"):
        await recovery.resolve(resolution(identity, Evidence.KNOWN))
    results = await asyncio.gather(*(recovery.resolve(resolution(identity)) for _ in range(2)))
    assert sorted(changed for _, changed in results) == [False, True]
    assert not await recovery.pending(1)
    assert (await recovery.inspect(identity)).resolution == Evidence.ABSENT
    with pytest.raises(ConversationConflictError):
        await service.submit(command)
    current = await conversations.get(initial.id)
    assert current.message_count == 1
    await claim(db, current, uuid4())


async def test_resolution_audit_rollback(turn_database: Database) -> None:
    db = turn_database
    first = Conversation.create(now=NOW)
    await SQLAlchemyConversationRepository(db, max_page_size=2).create(first)
    _, turn = await claim(db, first, uuid4())
    async with db.session() as session, session.begin():
        await session.execute(
            text(
                "CREATE TRIGGER deny_audit BEFORE INSERT ON "
                "conversation_turn_resolutions BEGIN SELECT RAISE(ABORT, 'rollback'); END"
            )
        )
    recovery = SQLAlchemyTurnRecovery(db, clock=lambda: LATER)
    with pytest.raises(IntegrityError):
        await recovery.resolve(resolution(turn.id))
    assert (await recovery.inspect(turn.id)).turn == turn
    async with db.session() as session:
        assert await session.get(TurnResolutionRecord, turn.id) is None


@pytest.mark.parametrize(
    "state",
    [
        Evidence.KNOWN,
        Evidence.UNKNOWN,
        Evidence.RESERVED,
        Evidence.DISPATCHED,
        Evidence.CANCELLED,
        Evidence.INVALID,
    ],
)
async def test_resolution_ledger(turn_database: Database, state: Evidence) -> None:
    db = turn_database
    service, adapter = await local_service(db, "timeout")
    conversation = await service.create()
    identity = uuid4()
    with pytest.raises(FallbackStoppedError):
        await service.submit(
            TurnCommand(
                conversation_id=conversation.id, request_id=identity, content="mensaje privado"
            )
        )
    async with db.session() as session, session.begin():
        ledger = await session.get(AIUsageReservation, identity)
        assert ledger is not None
        if state == Evidence.KNOWN:
            ledger.actual_tokens = 5
        if state in (Evidence.RESERVED, Evidence.DISPATCHED, Evidence.CANCELLED):
            ledger.status = state.value
            if state != Evidence.CANCELLED:
                ledger.finalized_at = None
            if state != Evidence.DISPATCHED:
                ledger.dispatched_at = None
        if state == Evidence.INVALID:
            ledger.mode = "probe"
        original = (
            ledger.status,
            ledger.actual_tokens,
            ledger.accounted_tokens,
            ledger.finalized_at,
        )
    recovery = SQLAlchemyTurnRecovery(db, clock=lambda: LATER)
    snapshot = await recovery.inspect(identity)
    assert snapshot.evidence == state and snapshot.provider == "test"
    if state in (Evidence.RESERVED, Evidence.DISPATCHED, Evidence.INVALID):
        with pytest.raises(RecoveryBlocked):
            await recovery.resolve(resolution(identity, state))
        assert (await service.get_turn(identity)).status == TurnStatus.PENDING
        if state != Evidence.INVALID:
            economics = SQLAlchemyReservationRecoveryRepository(db, clock=lambda: LATER)
            with (
                db.execution_guard(identity),
                pytest.raises(ReservationConflict, match="ownership"),
            ):
                await economics.recover(
                    RecoveryCommand(
                        provider_slug="test",
                        reservation_id=identity,
                        minimum_age_seconds=60,
                        reference="offline",
                        confirm_offline=True,
                    )
                )
    else:
        item, changed = await recovery.resolve(resolution(identity, state))
        assert changed and item.turn.status == TurnStatus.FAILED and item.resolution == state
        assert item.turn.assistant_message_id is None
        assert not (await recovery.resolve(resolution(identity, state)))[1]
    async with db.session() as session:
        after = await session.get(AIUsageReservation, identity)
        assert after is not None
        assert (
            after.status,
            after.actual_tokens,
            after.accounted_tokens,
            after.finalized_at,
        ) == original
    assert len(adapter.requests) == 1


async def test_cli_two_turns(
    turn_database: Database, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    service, adapter = await local_service(turn_database, "success")
    parser = build_parser()

    async def invoke(*args: str) -> str:
        await execute(
            parser.parse_args(args),
            service=service,
            conversations=SQLAlchemyConversationRepository(turn_database, max_page_size=20),
            recovery=SQLAlchemyTurnRecovery(turn_database),
        )
        return capsys.readouterr().out

    conversation = str(json.loads(await invoke("create"))["conversation"])
    for message in ("primero", "segundo"):
        monkeypatch.setattr(sys, "stdin", StringIO(message + "\n"))
        identity = str(uuid4())
        assert "respuesta" in await invoke("send", conversation, "--turn", identity)
        status = await invoke("status", identity)
        assert "completed" in status and "respuesta" not in status and message not in status
    assert [m.content for m in adapter.requests[-1].messages] == ["primero", "respuesta", "segundo"]
    history = await invoke("history", conversation, "--limit", "1", "--before", "4")
    assert "segundo" in history and "primero" not in history
    assert json.loads(await invoke("pending")) == []
    with pytest.raises(ConversationValidationError):
        await invoke("pending", "--limit", "101")
    with pytest.raises(ConversationValidationError):
        ResolveTurn(turn_id=uuid4(), expected=Evidence.ABSENT, confirm_offline=False)
    with pytest.raises(ConversationValidationError):
        ResolveTurn(
            turn_id=uuid4(), expected=Evidence.ABSENT, confirm_offline=True, minimum_age_seconds=59
        )


async def test_process_lock_and_cli_recovery(turn_database: Database) -> None:
    db = turn_database
    # Use a fixed historical date, independent of the machine running the CLI.
    now = datetime(2020, 1, 1, tzinfo=UTC)
    old = Conversation.create(now=now)
    repo = SQLAlchemyConversationRepository(db, max_page_size=3)
    await repo.create(old)
    current, message = old.append(role=ConversationRole.USER, content="private-body", now=now)
    turn = Turn(
        id=uuid4(),
        conversation_id=old.id,
        user_message_id=message.id,
        created_at=now,
        updated_at=now,
    )
    await SQLAlchemyTurnRepository(db).begin(previous=old, updated=current, user=message, turn=turn)

    async def resolve_cli(expected_code: int) -> bytes:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "vaguito.cli.conversation",
            "resolve",
            str(turn.id),
            "--expected",
            "absent",
            "--confirm-offline",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, err = await asyncio.wait_for(process.communicate(), timeout=30)
        assert process.returncode == expected_code
        assert b"private-body" not in out + err
        return out

    with db.execution_guard(turn.id):
        await resolve_cli(1)
    assert (await SQLAlchemyTurnRepository(db).get(turn.id)).status == TurnStatus.PENDING
    assert json.loads(await resolve_cli(0))["changed"] is True
    assert (await repo.get(old.id)) == current


async def test_explicit_memory_across_conversations(
    turn_database: Database, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db = turn_database
    service, adapter = await local_service(db, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(db), clock=lambda: NOW)
    included = await memory.remember("color", "verde")
    await memory.remember("privado", "omitido")
    a = await service.create()
    b = await service.create(system_instruction="Respondé brevemente.")
    for conversation in (a, b):
        args = build_parser().parse_args(
            ["send", str(conversation.id), "--memory", str(included.version)]
        )
        monkeypatch.setattr(sys, "stdin", StringIO("¿Cuál es mi color?\n"))
        await execute(
            args,
            recovery=SQLAlchemyTurnRecovery(db),
            conversations=SQLAlchemyConversationRepository(db, max_page_size=10),
            service=service,
        )
        result = capsys.readouterr()
        assert "verde" not in result.out + result.err
        request = adapter.requests[-1]
        assert request.system_instruction == conversation.system_instruction
        assert len(request.messages) == 1
        assert request.messages[0].role.value == "user"
        assert '"color":"verde"' in request.messages[0].content
        assert "omitido" not in request.messages[0].content
        assert request.messages[0].content.endswith("¿Cuál es mi color?")
    await service.submit(TurnCommand(conversation_id=b.id, request_id=uuid4(), content="otra"))
    assert [m.content for m in adapter.requests[-1].messages] == [
        "¿Cuál es mi color?",
        "respuesta",
        "otra",
    ]
    await memory.forget(included.version)
    with pytest.raises(MemoryConflict):
        await service.submit(
            TurnCommand(
                conversation_id=b.id,
                request_id=uuid4(),
                content="no enviar",
                memory_versions=(included.version,),
            )
        )
    assert len(adapter.requests) == 3
    assert (
        await SQLAlchemyConversationRepository(db, max_page_size=10).get(b.id)
    ).message_count == 4
    assert not await SQLAlchemyTurnRecovery(db).pending(10)


async def test_chat_gated_memory_goes_through_governed_turn(turn_database: Database) -> None:
    service, adapter = await local_service(turn_database, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(turn_database), clock=lambda: NOW)
    await memory.remember("nombre", "Lucas")
    await memory.remember("color_favorito", "verde")
    await memory.remember("nombre_asistente", "Vaguito")
    await memory.remember("privado", "otro dato")
    output: list[str] = []
    answers = iter(["no", "ENVIAR", "sí", "ENVIAR"])
    chat = Chat(
        memory=AdaptiveMemory(memory),
        service=service,
        max_content_bytes=8192,
        ask=lambda _: next(answers),
        write=output.append,
    )
    question = "¿Cómo me llamo, cuál es mi color favorito y cómo te llamás vos?"
    await chat.process(question)
    assert chat.conversation_id is None and not adapter.requests
    await chat.process(question)
    first = chat.conversation_id
    assert first is not None
    (request,) = adapter.requests
    assert request.system_instruction is None
    text_sent = request.messages[0].content
    assert all(v in text_sent for v in ("Lucas", "verde", "Vaguito"))
    assert "otro dato" not in text_sent and text_sent.endswith(question)
    await chat.process("Olvidá mi color favorito")
    assert chat.conversation_id is None and len(adapter.requests) == 1
    await chat.process("¿Cómo me llamo?")
    assert len(adapter.requests) == 2 and len(adapter.requests[-1].messages) == 1
    assert "verde" not in adapter.requests[-1].messages[0].content
    assert "Vaguito" not in adapter.requests[-1].messages[0].content


async def test_chat_budget_declines_external_send(turn_database: Database) -> None:
    service, adapter = await local_service(turn_database, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(turn_database), clock=lambda: NOW)
    await memory.remember("nombre", "Ana")
    output: list[str] = []
    chat = Chat(
        memory=AdaptiveMemory(memory),
        service=service,
        max_content_bytes=40,
        ask=lambda _: pytest.fail("unexpected prompt"),
        write=output.append,
    )
    await chat.process("¿Cómo me llamo?")
    assert not adapter.requests and chat.conversation_id is None
    assert any("presupuesto" in line for line in output)


async def test_semantic_hybrid_privacy_and_ledger(turn_database: Database) -> None:
    service, adapter = await local_service(turn_database, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(turn_database), clock=lambda: NOW)
    await memory.remember("comida_favorita", "pizza")
    await memory.remember("ciudad", "dato privado")
    outputs: list[str] = []
    answers = iter(["no", "INTERPRETAR", "no", "INTERPRETAR", "VER"])
    chat = Chat(
        memory=AdaptiveMemory(memory),
        service=None,
        max_content_bytes=8192,
        semantic=SemanticMemory(GovernedInterpreter(service)),
        ask=lambda _: next(answers),
        write=outputs.append,
    )
    await chat.process("¿Qué cocino?")
    assert "pizza" in outputs[-1]
    outputs.clear()
    question = "¿Qué plato elegiría siempre?"
    await chat.process(question)
    assert not adapter.requests
    adapter.answer = "LEER comida_favorita"
    await chat.process(question)
    assert not any("pizza" in line for line in outputs)
    await chat.process(question)
    assert "pizza" in outputs[-1]
    assert len(adapter.requests) == 2 and chat.conversation_id is None
    ids = [UUID(s.rsplit(" ", 1)[1]) for s in outputs if s.startswith("Turno de interpretación")]
    assert len(set(ids)) == 2
    conversations: set[UUID] = set()
    for request, identity in zip(adapter.requests, ids, strict=True):
        assert request.system_instruction == INSTRUCTION
        assert [m.content for m in request.messages] == [question]
        assert "pizza" not in INSTRUCTION and "dato privado" not in INSTRUCTION
        item = await SQLAlchemyTurnRecovery(turn_database).inspect(identity)
        assert item.turn.status == TurnStatus.COMPLETED and item.evidence == Evidence.KNOWN
        conversations.add(item.turn.conversation_id)
    assert len(conversations) == 2


async def test_semantic_double_consent_and_invalid_output(turn_database: Database) -> None:
    service, adapter = await local_service(turn_database, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(turn_database), clock=lambda: NOW)
    old = await memory.remember("comida_favorita", "pizza")
    answers = iter(["INTERPRETAR", "VER", "no", "INTERPRETAR", "VER", "sí", "INTERPRETAR"])
    outputs: list[str] = []
    chat = Chat(
        memory=AdaptiveMemory(memory),
        service=None,
        max_content_bytes=8192,
        semantic=SemanticMemory(GovernedInterpreter(service)),
        ask=lambda _: next(answers),
        write=outputs.append,
    )
    message = "Si me das a elegir, prefiero las empanadas"
    adapter.answer = "PROPONER comida_favorita empanadas"
    await chat.process(message)
    assert await memory.show(old.version) == old
    await chat.process(message)
    (new,) = await memory.page()
    assert new.version != old.version and new.value == "empanadas"
    adapter.answer = "BORRAR comida_favorita"
    with pytest.raises(MemoryProblem):
        await chat.process("¿Qué plato elegiría siempre?")
    assert await memory.show(new.version) == new
    assert not any("BORRAR" in s for s in outputs)
    assert len(adapter.requests) == 3


async def test_semantic_timeout_is_not_replayed(turn_database: Database) -> None:
    service, adapter = await local_service(turn_database, "timeout")
    identity = uuid4()
    with pytest.raises(FallbackStoppedError):
        await SemanticMemory(GovernedInterpreter(service)).interpret(
            "¿Qué plato elegiría siempre?", request_id=identity, approved=True
        )
    assert len(adapter.requests) == 1
    assert (await service.get_turn(identity)).status == TurnStatus.PENDING


async def test_semantic_duplicate_uuid_blocks_before_second_dispatch(
    turn_database: Database,
) -> None:
    service, adapter = await local_service(turn_database, "success")
    adapter.answer = "NINGUNA"
    semantic = SemanticMemory(GovernedInterpreter(service))
    identity = uuid4()
    await semantic.interpret("¿Qué plato elegiría siempre?", request_id=identity, approved=True)
    with pytest.raises(ConversationConflictError):
        await semantic.interpret("¿Qué otro plato elegiría?", request_id=identity, approved=True)
    assert len(adapter.requests) == 1
    assert (await service.get_turn(identity)).status == TurnStatus.COMPLETED


async def test_natural_history_and_profile_boundaries(turn_database: Database) -> None:
    service, adapter = await local_service(turn_database, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(turn_database), clock=lambda: NOW)
    original = await memory.remember("comida_favorita", "tarta")
    await memory.remember("privado", "oculto")
    replies = iter(
        [
            "CHARLAR",
            "¿Qué preparo?",
            "No quiero eso, ¿alguna otra idea?",
            "/nuevo",
            "¿Y mañana?",
            "/sinmemoria",
            "Hola",
            "/salir",
        ]
    )
    output: list[str] = []
    await console(
        service,
        memory,
        keys=("comida_favorita",),
        max_bytes=4096,
        ask=lambda _: next(replies),
        write=output.append,
    )
    first, second, fresh, cleared = adapter.requests
    assert [len(x.messages) for x in adapter.requests] == [1, 3, 1, 1]
    assert second.messages[0].content == "¿Qué preparo?"
    assert second.messages[1].content == adapter.answer
    assert all("tarta" in x.messages[-1].content for x in (first, second, fresh))
    assert cleared.messages[0].content == "Hola"
    assert all("oculto" not in msg.content for req in adapter.requests for msg in req.messages)
    assert all(req.system_instruction for req in adapter.requests)
    assert await memory.show(original.version) == original
    assert len(await memory.page()) == 2
    assert not await SQLAlchemyTurnRecovery(turn_database).pending(10)


async def test_natural_cancellation_and_private_input(turn_database: Database) -> None:
    service, adapter = await local_service(turn_database, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(turn_database), clock=lambda: NOW)
    for inputs in [
        ["no"],
        [
            "CHARLAR",
            "/bad",
            "Mi contraseña es privada",
            "No compartas esto",
            "Olvidá mi ciudad",
            "/salir",
        ],
    ]:
        replies = iter(inputs)
        await console(
            service,
            memory,
            keys=(),
            max_bytes=4096,
            ask=lambda _, it=replies: next(it),
            write=lambda _: None,
        )
    assert not adapter.requests


async def test_natural_expired_selection_and_budget(turn_database: Database) -> None:
    service, adapter = await local_service(turn_database, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(turn_database), clock=lambda: NOW)
    original = await memory.remember("club", "equipo")

    async def stale_create(*, system_instruction: str | None = None) -> Conversation:
        await memory.change(original.version, "otro")
        return await service.create(system_instruction=system_instruction)

    class Changed:
        create = staticmethod(stale_create)
        submit = staticmethod(service.submit)

    replies = iter(["CHARLAR", "Hola"])
    out: list[str] = []
    await console(
        Changed(),
        memory,
        keys=("club",),
        max_bytes=4096,
        ask=lambda _: next(replies),
        write=out.append,
    )
    assert "Cambió" in out[-1]
    for keys in [("inexistente",), ("club", "club")]:
        with pytest.raises(MemoryProblem):
            await console(
                service, memory, keys=keys, max_bytes=4096, ask=lambda _: "", write=out.append
            )
    replies = iter(["CHARLAR", "Hola", "/salir"])
    await console(
        service, memory, keys=("club",), max_bytes=4, ask=lambda _: next(replies), write=out.append
    )
    assert not adapter.requests


async def test_natural_timeout_stops_session(turn_database: Database) -> None:
    service, adapter = await local_service(turn_database, "timeout")
    memory = MemoryService(SQLAlchemyMemoryRepository(turn_database), clock=lambda: NOW)
    replies = iter(["CHARLAR", "Hola"])
    with pytest.raises(FallbackStoppedError):
        await console(
            service,
            memory,
            keys=(),
            max_bytes=4096,
            ask=lambda _: next(replies),
            write=lambda _: None,
        )
    assert len(adapter.requests) == 1
    assert len(await SQLAlchemyTurnRecovery(turn_database).pending(10)) == 1


async def test_natural_style_feedback_is_context_not_a_profile_edit(
    turn_database: Database,
) -> None:
    service, adapter = await local_service(turn_database, "success")
    memory = MemoryService(SQLAlchemyMemoryRepository(turn_database), clock=lambda: NOW)
    item = await memory.remember("pasatiempo", "cerámica")
    feedback = "No hace falta que me hables de eso todo el tiempo."
    next_topic = "¿Cómo funciona un eclipse?"
    replies = iter(["CHARLAR", feedback, next_topic, "/salir"])
    await console(
        service,
        memory,
        keys=("pasatiempo",),
        max_bytes=4096,
        ask=lambda _: next(replies),
        write=lambda _: None,
    )
    first, second = adapter.requests
    assert first.system_instruction == second.system_instruction == GUIDANCE
    assert "cerámica" not in GUIDANCE
    assert second.messages[0].content == feedback
    assert second.messages[-1].content.endswith(next_topic)
    assert await memory.page() == (item,)
