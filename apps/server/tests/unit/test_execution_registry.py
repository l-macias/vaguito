from dataclasses import dataclass

import pytest
from vaguito.modules.ai.application.execution_registry import (
    ExecutionRegistry,
)
from vaguito.modules.ai.domain.execution_errors import (
    ExecutionAdapterNotRegisteredError,
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    FinishReason,
    TextGenerationRequest,
    TextGenerationResponse,
    TokenUsage,
)


@dataclass(frozen=True, slots=True)
class ExampleAdapter:
    adapter: str

    async def generate(
        self,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> TextGenerationResponse:
        return TextGenerationResponse(
            text="Example response",
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(total_tokens=10),
        )


def test_registry_registers_text_adapter() -> None:
    registry = ExecutionRegistry()
    adapter = ExampleAdapter("example")

    registry.register_text(adapter)

    assert registry.get_text("example") is adapter
    assert registry.contains_text("example")


def test_registry_rejects_duplicate_adapter() -> None:
    registry = ExecutionRegistry()

    registry.register_text(
        ExampleAdapter("example"),
    )

    with pytest.raises(ExecutionConfigurationError):
        registry.register_text(
            ExampleAdapter("example"),
        )


@pytest.mark.parametrize(
    "name",
    ["", " ", " example", "example ", "x" * 65],
)
def test_registry_rejects_invalid_adapter_name(
    name: str,
) -> None:
    registry = ExecutionRegistry()

    with pytest.raises(ExecutionConfigurationError):
        registry.register_text(
            ExampleAdapter(name),
        )


def test_registry_rejects_unknown_adapter() -> None:
    registry = ExecutionRegistry()

    with pytest.raises(
        ExecutionAdapterNotRegisteredError,
    ):
        registry.get_text("missing")


def test_registry_lists_adapters_in_stable_order() -> None:
    registry = ExecutionRegistry()

    registry.register_text(
        ExampleAdapter("zeta"),
    )

    registry.register_text(
        ExampleAdapter("alpha"),
    )

    assert registry.list_text_adapters() == (
        "alpha",
        "zeta",
    )
