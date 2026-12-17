"""Trusted in-process adapter. No transport, enrollment or caller-supplied identity."""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from vaguito.modules.ai.infrastructure.token_estimation_settings import TokenEstimationSettings
from vaguito.modules.conversation.application.turn_service import utc_now
from vaguito.modules.conversation.domain.exceptions import ConversationNotFoundError
from vaguito.modules.conversation.domain.turns import TurnCommand, TurnResult
from vaguito.modules.conversation.infrastructure.ai_generator import RoutedGenerator
from vaguito.modules.conversation.infrastructure.private_dialogue import build_private_dialogue
from vaguito.modules.conversation.infrastructure.turn_settings import ConversationSettings
from vaguito.modules.household.application.authorization import AccessDenied
from vaguito.modules.household.application.credentials import LocalRequest
from vaguito.modules.household.infrastructure.sessions import LocalSessions
from vaguito.modules.memory.application.dialogue import GUIDANCE
from vaguito.modules.memory.domain.spanish import check_privacy


class LocalChat:
    """One admission per message. Only use with a previously approved gateway."""

    def __init__(
        self,
        sessions: LocalSessions,
        *,
        gateway: RoutedGenerator,
        conversation_settings: ConversationSettings,
        token_settings: TokenEstimationSettings,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._sessions = sessions
        self._gateway = gateway
        self._settings = conversation_settings
        self._tokens = token_settings
        self._clock = clock

    async def send(
        self, request: LocalRequest, *, content: str, conversation_id: UUID | None = None
    ) -> TurnResult:
        async with self._sessions.private_request(request) as profile:
            check_privacy(content, dialogue=True)
            dialogue = build_private_dialogue(
                profile,
                gateway=self._gateway,
                conversation_settings=self._settings,
                token_settings=self._tokens,
                clock=self._clock,
            )
            if conversation_id is None:
                conversation_id = (await dialogue.turns.create(system_instruction=GUIDANCE)).id
            command = TurnCommand(
                request_id=request.request_id, conversation_id=conversation_id, content=content
            )
            try:
                result = await dialogue.turns.submit(command)
            except ConversationNotFoundError:
                raise AccessDenied() from None
        return result
