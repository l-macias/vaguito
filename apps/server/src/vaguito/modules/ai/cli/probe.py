import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from vaguito.core.config import get_settings
from vaguito.infrastructure.database.engine import Database
from vaguito.modules.ai.domain.exceptions import AIDomainError
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.technical_probe import (
    ProbeStatus,
    TextProbeCommand,
)
from vaguito.modules.ai.infrastructure.providers.gemini.text_settings import (
    GeminiExecutionSettings,
    validate_transport_timeout,
)
from vaguito.modules.ai.infrastructure.token_estimation_settings import (
    TokenEstimationSettings,
)
from vaguito.modules.ai.infrastructure.verification_composition import (
    build_technical_verification,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Vaguito technical capability verification.",
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    text = commands.add_parser(
        "text",
        help="Verify basic text generation capability.",
    )

    text.add_argument(
        "--provider",
        required=True,
    )

    text.add_argument(
        "--model",
        required=True,
    )

    text.add_argument(
        "--request-id",
        required=True,
        type=UUID,
    )

    text.add_argument(
        "--max-output-tokens",
        required=True,
        type=int,
    )

    text.add_argument(
        "--evidence-ttl-seconds",
        required=True,
        type=int,
    )

    text.add_argument(
        "--timeout-seconds",
        required=True,
        type=float,
    )

    text.add_argument(
        "--confirm-external",
        action="store_true",
        required=True,
        help="Explicitly confirm a potentially external request.",
    )

    return parser


async def run(
    args: argparse.Namespace,
) -> int:
    if not args.confirm_external:
        raise ExecutionConfigurationError("External execution confirmation is required.")

    command = TextProbeCommand(
        request_id=args.request_id,
        provider_slug=args.provider,
        external_id=args.model,
        max_output_tokens=args.max_output_tokens,
        evidence_ttl_seconds=args.evidence_ttl_seconds,
    )

    validate_transport_timeout(
        args.timeout_seconds,
    )

    settings = get_settings()

    if not settings.ai_free_only:
        raise ExecutionConfigurationError("Technical probes require free-only configuration.")

    gemini_settings = GeminiExecutionSettings()

    if not gemini_settings.ai_gemini_text_enabled:
        raise ExecutionConfigurationError("Gemini text execution is disabled.")

    token_settings = TokenEstimationSettings()

    database = Database(
        settings.database_url,
    )

    try:
        service = build_technical_verification(
            database,
            settings=settings,
            gemini_settings=gemini_settings,
            token_settings=token_settings,
            timeout_seconds=args.timeout_seconds,
        )

        result = await service.verify_text(
            command,
        )

        print(
            json.dumps(
                asdict(result),
                default=str,
                indent=2,
            ),
        )

        return 0 if result.status == ProbeStatus.VERIFIED else 1

    finally:
        await database.close()


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    try:
        exit_code = asyncio.run(
            run(args),
        )

    except AIDomainError as exc:
        print(
            f"Technical probe rejected: {exc}",
            file=sys.stderr,
        )

        exit_code = 1

    except ValidationError:
        print(
            "Technical probe configuration is invalid.",
            file=sys.stderr,
        )

        exit_code = 1

    except SQLAlchemyError:
        print(
            "Technical probe persistence failed. Inspect the usage ledger before retrying.",
            file=sys.stderr,
        )

        exit_code = 1

    except KeyboardInterrupt:
        print(
            "Technical probe interrupted. Inspect the usage ledger before retrying.",
            file=sys.stderr,
        )

        exit_code = 130

    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
