import argparse
import asyncio

from vaguito.core.config import get_settings
from vaguito.infrastructure.security.credentials import (
    EnvironmentCredentialResolver,
)
from vaguito.modules.ai.domain.entities import Provider
from vaguito.modules.ai.domain.provider_errors import ProviderError
from vaguito.modules.ai.infrastructure.providers.gemini.adapter import (
    GeminiDiscoveryAdapter,
)


async def discover(
    credential_ref: str,
    timeout_seconds: float,
) -> None:
    settings = get_settings()

    adapter = GeminiDiscoveryAdapter(
        credentials=EnvironmentCredentialResolver(
            secrets_file=settings.ai_secrets_file,
        ),
        timeout_seconds=timeout_seconds,
    )

    provider = Provider(
        slug="diagnostic",
        display_name="Gemini Diagnostics",
        adapter=adapter.adapter,
        credential_ref=credential_ref,
    )

    models = await adapter.discover_models(provider)

    print(f"\nDiscovered models: {len(models)}\n")

    for model in models:
        print(model.external_id)
        print(f"  Name: {model.display_name}")
        print(f"  Operations: {', '.join(model.supported_operations)}")
        print(f"  Input token limit: {model.input_token_limit}")
        print(f"  Output token limit: {model.output_token_limit}")
        print()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Discover available Gemini models.",
    )

    parser.add_argument(
        "--credential-ref",
        required=True,
    )

    parser.add_argument(
        "--timeout",
        type=float,
        required=True,
    )

    args = parser.parse_args()

    credential_ref = str(args.credential_ref)
    timeout_seconds = float(args.timeout)

    try:
        asyncio.run(
            discover(
                credential_ref=credential_ref,
                timeout_seconds=timeout_seconds,
            ),
        )
    except ProviderError as exc:
        parser.exit(1, f"Provider error: {exc}\n")


if __name__ == "__main__":
    main()
