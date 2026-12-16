from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from uuid import UUID

from vaguito.modules.ai.application.execution_registry import (
    PreparedTextExecution,
)
from vaguito.modules.ai.domain.enums import RoutePurpose
from vaguito.modules.ai.domain.inference import (
    ExecutionTarget,
    MessageRole,
    TextGenerationRequest,
    TextGenerationResponse,
    TextMessage,
    TokenEstimate,
)
from vaguito.modules.ai.domain.routing import (
    RoutingCandidate,
    RoutingRequest,
)
from vaguito.modules.ai.domain.technical_eligibility import RoutingSnapshot

NOW = datetime(2026, 12, 16, 15, tzinfo=UTC)
FUTURE = NOW + timedelta(hours=1)


class FakeSnapshots:
    def __init__(self, snapshots: Mapping[UUID, RoutingSnapshot]) -> None:
        self.snapshots = snapshots
        self.calls = 0

    async def load_many(
        self, candidates: tuple[RoutingCandidate, ...]
    ) -> Mapping[UUID, RoutingSnapshot]:
        self.calls += 1
        return {
            c.route_id: self.snapshots[c.route_id]
            for c in candidates
            if c.route_id in self.snapshots
        }


class FakeEstimator:
    def __init__(self, *, error: Exception | None = None, output_tokens: int = 128) -> None:
        self.error = error
        self.output_tokens = output_tokens
        self.calls = 0

    def estimate(self, target: ExecutionTarget, request: TextGenerationRequest) -> TokenEstimate:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return TokenEstimate(input_tokens=100, output_tokens=self.output_tokens)


class FakeAdapter:
    adapter = "test"

    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.preparations = 0
        self.executions = 0

    async def generate(
        self, target: ExecutionTarget, request: TextGenerationRequest
    ) -> TextGenerationResponse:
        self.executions += 1
        raise AssertionError("External execution is forbidden during routing.")

    def prepare(
        self, target: ExecutionTarget, request: TextGenerationRequest
    ) -> PreparedTextExecution:
        self.preparations += 1
        if self.error is not None:
            raise self.error

        async def execute() -> TextGenerationResponse:
            return await self.generate(target, request)

        return execute


def request() -> RoutingRequest:
    return RoutingRequest(
        purpose=RoutePurpose.CONVERSATION,
        request=TextGenerationRequest(
            messages=(TextMessage(role=MessageRole.USER, content="Hello"),),
            max_output_tokens=128,
        ),
    )
