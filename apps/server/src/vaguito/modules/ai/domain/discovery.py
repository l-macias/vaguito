from dataclasses import dataclass
from typing import Protocol

from vaguito.modules.ai.domain.entities import Provider
from vaguito.modules.ai.domain.validation import (
    validate_text,
    validate_token_limit,
    validate_unique_strings,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscoveredModel:
    external_id: str
    display_name: str

    capabilities: tuple[str, ...] = ()
    supported_operations: tuple[str, ...] = ()
    input_token_limit: int | None = None
    output_token_limit: int | None = None

    def __post_init__(self) -> None:
        validate_text(self.external_id, "external_id", 255)
        validate_text(self.display_name, "display_name", 255)

        validate_unique_strings(
            self.capabilities,
            "capabilities",
            64,
        )

        validate_unique_strings(
            self.supported_operations,
            "supported_operations",
            128,
        )

        validate_token_limit(
            self.input_token_limit,
            "input_token_limit",
        )

        validate_token_limit(
            self.output_token_limit,
            "output_token_limit",
        )


class ModelDiscoveryProvider(Protocol):
    @property
    def adapter(self) -> str: ...

    async def discover_models(
        self,
        provider: Provider,
    ) -> tuple[DiscoveredModel, ...]: ...


class CredentialResolver(Protocol):
    def resolve(self, reference: str) -> str: ...
