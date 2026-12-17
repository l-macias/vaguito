"""Local turn console. Message bodies are read from stdin, never argv."""

import argparse
import asyncio
import json
import sys
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.infrastructure.fallback_settings import FallbackSettings
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import GeminiExecutionSettings
from vaguito.modules.ai.infrastructure.routing_settings import RoutingSettings
from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.application.turn_service import ConversationService
from vaguito.modules.conversation.domain.exceptions import (
    ConversationConflictError,
    ConversationNotFoundError,
    ConversationValidationError,
)
from vaguito.modules.conversation.domain.recovery import (
    Evidence,
    Inspection,
    RecoveryBlocked,
    RecoveryRepository,
    ResolveTurn,
)
from vaguito.modules.conversation.domain.repositories import ConversationRepository
from vaguito.modules.conversation.domain.turns import (
    GenerationRejectedError,
    TurnCommand,
    TurnNotFoundError,
)
from vaguito.modules.conversation.infrastructure.recovery import SQLAlchemyTurnRecovery
from vaguito.modules.conversation.infrastructure.repository import SQLAlchemyConversationRepository
from vaguito.modules.conversation.infrastructure.turn_composition import (
    build_operational_conversation_service,
)
from vaguito.modules.conversation.infrastructure.turn_settings import (
    ConversationSettings,
    effective_context_limits,
)
from vaguito.modules.memory.domain.entry import MemoryProblem


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vaguito-conversation")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create")
    send = commands.add_parser("send", help="Enviar una línea por entrada estándar.")
    send.add_argument("conversation", type=UUID)
    send.add_argument("--turn", type=UUID, default=None)
    send.add_argument(
        "--memory",
        action="append",
        type=UUID,
        default=[],
        help="Adjuntar esta versión al proveedor solo para este turno. Repetible.",
    )
    history = commands.add_parser("history")
    history.add_argument("conversation", type=UUID)
    history.add_argument("--limit", type=int, default=20)
    history.add_argument("--before", type=int)
    commands.add_parser("pending").add_argument("--limit", type=int, default=20)
    commands.add_parser("status").add_argument("turn", type=UUID)
    resolve = commands.add_parser("resolve", help="Cerrar sin respuesta ni reenvío.")
    resolve.add_argument("turn", type=UUID)
    resolve.add_argument("--expected", type=Evidence, choices=list(Evidence), required=True)
    resolve.add_argument("--confirm-offline", action="store_true", required=True)
    resolve.add_argument("--minimum-age-seconds", type=int, default=300)
    return parser


def metadata(item: Inspection) -> dict[str, object]:
    return dict(
        turn=str(item.turn.id),
        conversation=str(item.turn.conversation_id),
        status=item.turn.status,
        ledger=item.evidence,
        provider=item.provider,
        last_activity=item.last_activity.isoformat(),
        resolution=item.resolution,
    )


def emit(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False), flush=True)


async def execute(
    args: argparse.Namespace,
    *,
    recovery: RecoveryRepository,
    conversations: ConversationRepository,
    service: ConversationService | None = None,
    max_bytes: int = 8192,
) -> None:
    match args.command:
        case "pending":
            emit([metadata(item) for item in await recovery.pending(args.limit)])
        case "status":
            emit(metadata(await recovery.inspect(args.turn)))
        case "resolve":
            item, changed = await recovery.resolve(
                ResolveTurn(
                    turn_id=args.turn,
                    expected=args.expected,
                    confirm_offline=args.confirm_offline,
                    minimum_age_seconds=args.minimum_age_seconds,
                )
            )
            emit({**metadata(item), "changed": changed})
        case "history":
            conversation = await conversations.get(args.conversation)
            messages = await conversations.read_messages(
                conversation_id=conversation.id,
                before_sequence=args.before,
                limit=args.limit,
                expected_revision=conversation.revision,
            )
            emit(
                dict(
                    conversation=str(conversation.id),
                    status=conversation.status,
                    revision=conversation.revision,
                    count=conversation.message_count,
                    messages=[
                        dict(sequence=m.sequence, role=m.role, content=m.content) for m in messages
                    ],
                )
            )
        case "create" if service is not None:
            emit(dict(conversation=str((await service.create()).id)))
        case "send" if service is not None:
            if sys.stdin.isatty():
                print("Mensaje > ", end="", file=sys.stderr, flush=True)
            content = sys.stdin.readline(max_bytes + 2).rstrip("\r\n")
            if len(content.encode("utf-8")) > max_bytes:
                raise ConversationValidationError
            command = TurnCommand(
                conversation_id=args.conversation,
                request_id=args.turn or uuid4(),
                content=content,
                memory_versions=tuple(args.memory),
            )
            print(f"Turno {command.request_id}", file=sys.stderr, flush=True)
            result = await service.submit(command)
            emit(
                dict(
                    turn=str(result.turn.id),
                    status=result.turn.status,
                    reply=result.assistant.content,
                )
            )
        case _:
            raise ValueError


def configured_service(
    database: Database,
    gemini: GeminiExecutionSettings,
    tokens: TokenEstimationSettings,
    limits: ConversationSettings,
) -> ConversationService:
    return build_operational_conversation_service(
        database,
        settings=get_settings(),
        gemini_settings=gemini,
        token_settings=tokens,
        routing_settings=RoutingSettings(),
        fallback_settings=FallbackSettings(),
        conversation_settings=limits,
        timeout_seconds=gemini.ai_gemini_text_timeout_seconds,
    )


async def run(args: argparse.Namespace) -> None:
    settings = get_settings()
    database = Database(settings.database_url)
    try:
        service = None
        max_bytes = 8192
        if args.command in ("send", "create"):
            gemini = GeminiExecutionSettings()
            tokens = TokenEstimationSettings()
            limits = ConversationSettings()
            max_bytes = effective_context_limits(limits, tokens).max_message_bytes
            service = configured_service(database, gemini, tokens, limits)
        await execute(
            args,
            recovery=SQLAlchemyTurnRecovery(database),
            conversations=SQLAlchemyConversationRepository(database, max_page_size=100),
            service=service,
            max_bytes=max_bytes,
        )
    finally:
        await database.close()


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        asyncio.run(run(args))
    except MemoryProblem as exc:
        parser.exit(1, f"{exc}\n")
    except GenerationRejectedError:
        parser.exit(1, "Sin modelo elegible o ejecución rechazada antes del despacho.\n")
    except RecoveryBlocked as exc:
        parser.exit(1, f"{exc}\n")
    except (ConversationNotFoundError, TurnNotFoundError):
        parser.exit(1, "Conversación o turno inexistente.\n")
    except ConversationConflictError:
        parser.exit(1, "Turno pendiente, UUID utilizado o conflicto. Revisá pending y status.\n")
    except ConversationValidationError:
        parser.exit(1, "Entrada inválida o límite excedido. Revisá mensaje, contexto y límites.\n")
    except ValidationError:
        parser.exit(1, "Configuración inválida.\n")
    except SQLAlchemyError:
        parser.exit(1, "Error de base. Verificá migraciones y estado antes de continuar.\n")
    except KeyboardInterrupt:
        parser.exit(130, "Interrumpido. Consultá status antes de continuar.\n")
    except Exception:
        parser.exit(1, "Falló la operación. Consultá status y pending. No reenvíes el mensaje.\n")


if __name__ == "__main__":
    main()
