"""In-process handshake for a previously enrolled terminal in guest mode."""

from typing import Protocol

from vaguito.modules.household.application.credentials import LocalRequest
from vaguito.modules.terminal.domain.probe import acknowledge


class GuestAdmission(Protocol):
    async def admit_probe(self, request: LocalRequest) -> None: ...


async def exchange(admission: GuestAdmission, request: LocalRequest, body: bytes) -> bytes:
    reply = acknowledge(body, request.request_id)
    await admission.admit_probe(request)
    return reply
