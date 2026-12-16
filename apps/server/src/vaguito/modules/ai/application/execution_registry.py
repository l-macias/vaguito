from collections.abc import Awaitable, Callable

from vaguito.modules.ai.domain.execution_errors import (
    ExecutionAdapterNotRegisteredError,
    ExecutionConfigurationError,
)
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    TextExecutionAdapter,
    TextGenerationRequest,
    TextGenerationResponse,
)

type PreparedTextExecution = Callable[
    [],
    Awaitable[TextGenerationResponse],
]

type TextExecutionPreparer = Callable[
    [ExecutionTarget, TextGenerationRequest],
    PreparedTextExecution,
]


class ExecutionRegistry:
    def __init__(
        self,
        *,
        require_preflight: bool = False,
    ) -> None:
        self._require_preflight = require_preflight

        self._text_adapters: dict[
            str,
            TextExecutionAdapter,
        ] = {}

        self._text_preparers: dict[
            str,
            TextExecutionPreparer,
        ] = {}

    def register_text(
        self,
        adapter: TextExecutionAdapter,
        *,
        prepare: TextExecutionPreparer | None = None,
    ) -> None:
        name = adapter.adapter

        if not name or name != name.strip() or len(name) > 64:
            raise ExecutionConfigurationError("Invalid execution adapter identifier.")

        if name in self._text_adapters:
            raise ExecutionConfigurationError(
                f"Text execution adapter '{name}' is already registered."
            )

        if self._require_preflight and prepare is None:
            raise ExecutionConfigurationError("Execution adapter requires preflight support.")

        self._text_adapters[name] = adapter

        if prepare is not None:
            self._text_preparers[name] = prepare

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

    def prepare_text(
        self,
        name: str,
        target: ExecutionTarget,
        request: TextGenerationRequest,
    ) -> PreparedTextExecution:
        adapter = self.get_text(name)

        preparer = self._text_preparers.get(name)

        if preparer is not None:
            return preparer(
                target,
                request,
            )

        if self._require_preflight:
            raise ExecutionConfigurationError("Execution adapter has no preflight implementation.")

        async def execute() -> TextGenerationResponse:
            return await adapter.generate(
                target,
                request,
            )

        return execute

    def contains_text(
        self,
        name: str,
    ) -> bool:
        return name in self._text_adapters

    def has_text_preflight(self, name: str) -> bool:
        """Return whether an explicit local preparer is registered."""
        return name in self._text_preparers

    def list_text_adapters(self) -> tuple[str, ...]:
        return tuple(
            sorted(self._text_adapters),
        )
