from vaguito.modules.ai.domain.execution_errors import (
    ExecutionAdapterNotRegisteredError,
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.inference import TextExecutionAdapter


class ExecutionRegistry:
    def __init__(self) -> None:
        self._text_adapters: dict[str, TextExecutionAdapter] = {}

    def register_text(
        self,
        adapter: TextExecutionAdapter,
    ) -> None:
        name = adapter.adapter

        if not name or name != name.strip() or len(name) > 64:
            raise ExecutionConfigurationError("Invalid execution adapter identifier.")

        if name in self._text_adapters:
            raise ExecutionConfigurationError(
                f"Text execution adapter '{name}' is already registered."
            )

        self._text_adapters[name] = adapter

    def get_text(
        self,
        name: str,
    ) -> TextExecutionAdapter:
        adapter = self._text_adapters.get(name)

        if adapter is None:
            raise ExecutionAdapterNotRegisteredError(
                f"No text execution adapter is registered for '{name}'."
            )

        return adapter

    def contains_text(
        self,
        name: str,
    ) -> bool:
        return name in self._text_adapters

    def list_text_adapters(self) -> tuple[str, ...]:
        return tuple(
            sorted(self._text_adapters),
        )
