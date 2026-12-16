from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from vaguito.modules.ai.application.routed_inference_gateway import RoutedInferenceGateway
from vaguito.modules.ai.domain.enums import RoutePurpose
from vaguito.modules.ai.domain.execution_errors import ExecutionAuthorizationError
from vaguito.modules.ai.domain.inference import (
    MessageRole,
    TextExecutionResult,
    TextGenerationRequest,
    TextMessage,
    TokenEstimate,
)
from vaguito.modules.ai.domain.routed_execution import (
    NoEligibleModelError,
    RoutedTextExecutionCommand,
)
from vaguito.modules.ai.domain.routing import (
    CandidateAssessment,
    RoutingCandidate,
    RoutingContractError,
    RoutingDecision,
    RoutingRequest,
)


def command() -> RoutedTextExecutionCommand:
    return RoutedTextExecutionCommand(
        request_id=uuid4(),
        routing_request=RoutingRequest(
            purpose=RoutePurpose.CONVERSATION,
            request=TextGenerationRequest(
                messages=(TextMessage(role=MessageRole.USER, content="test"),), max_output_tokens=10
            ),
        ),
    )


class Router:
    def __init__(self, decision: RoutingDecision) -> None:
        self.decision = decision
        self.calls = 0

    async def select(self, request: RoutingRequest) -> RoutingDecision:
        self.calls += 1
        return self.decision


class FailingExecutor:
    def __init__(self) -> None:
        self.calls: list[tuple[UUID, RoutingRequest, CandidateAssessment]] = []

    async def generate_selected_text(
        self, *, request_id: UUID, request: RoutingRequest, assessment: CandidateAssessment
    ) -> TextExecutionResult:
        self.calls.append((request_id, request, assessment))
        raise ExecutionAuthorizationError("Selection changed.")


def test_nil_request_id() -> None:
    with pytest.raises(RoutingContractError):
        RoutedTextExecutionCommand(
            request_id=UUID(int=0), routing_request=command().routing_request
        )


async def test_no_selection_never_executes() -> None:
    decision = RoutingDecision(evaluated_at=datetime.now(UTC), assessments=())
    router = Router(decision)
    executor = FailingExecutor()
    gateway = RoutedInferenceGateway(router=router, executor=executor)
    with pytest.raises(NoEligibleModelError) as error:
        await gateway.generate_text(command())
    assert error.value.decision is decision
    assert router.calls == 1
    assert not executor.calls


async def test_selected_failure_is_not_retried() -> None:
    items = tuple(
        CandidateAssessment(
            candidate=RoutingCandidate(
                route_id=uuid4(),
                provider_id=uuid4(),
                model_id=uuid4(),
                provider_slug="test",
                external_id=str(i),
                priority=i,
                catalog_revision=0,
            ),
            estimate=TokenEstimate(input_tokens=10, output_tokens=10),
        )
        for i in range(2)
    )
    decision = RoutingDecision(
        evaluated_at=datetime.now(UTC),
        assessments=items,
        selected_route_id=items[0].candidate.route_id,
    )
    router = Router(decision)
    executor = FailingExecutor()
    gateway = RoutedInferenceGateway(router=router, executor=executor)
    cmd = command()
    with pytest.raises(ExecutionAuthorizationError, match="Selection changed"):
        await gateway.generate_text(cmd)
    assert router.calls == 1
    assert executor.calls == [(cmd.request_id, cmd.routing_request, items[0])]
