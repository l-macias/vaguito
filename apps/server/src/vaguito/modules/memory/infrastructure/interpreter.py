from uuid import UUID

from vaguito.modules.conversation.application.turn_service import ConversationService


class GovernedInterpreter:
    def __init__(self, service: ConversationService) -> None:
        self._service = service

    async def classify(self, *, request_id: UUID, content: str, instruction: str) -> str:
        result = await self._service.submit_isolated(
            request_id=request_id, content=content, system_instruction=instruction
        )
        return result.assistant.content
