from uuid import UUID, uuid4

import pytest
from vaguito.modules.terminal.domain.probe import InvalidProbe, acknowledge, ping, verify_reply

ID = UUID("1fcad437-c5f3-4581-a623-0f74519b235a")
BODY = b'{"v":1,"type":"ping","id":"1fcad437-c5f3-4581-a623-0f74519b235a"}'


def test_golden_frames() -> None:
    assert ping(ID) == BODY
    response = acknowledge(BODY, ID)
    assert response == BODY.replace(b"ping", b"pong")
    verify_reply(response, ID)
    with pytest.raises(InvalidProbe):
        verify_reply(response, uuid4())
    with pytest.raises(InvalidProbe):
        verify_reply(BODY, ID)
    with pytest.raises(InvalidProbe):
        ping(UUID(int=0))


@pytest.mark.parametrize(
    "bad",
    [
        b"",
        b"\xff",
        b"null",
        b"[]",
        BODY + b" " * 256,
        BODY.replace(b":1,", b":true,"),
        BODY.replace(b":1,", b":1.0,"),
        BODY.replace(b":1,", b":2,"),
        BODY.replace(b"ping", b"pong"),
        BODY.replace(b"ping", b"play"),
        BODY.replace(b'"id"', b'"actor"'),
        BODY.replace(b"{", b'{"v":1,'),
        BODY.replace(b"{", b'{"message":"private",'),
        BODY.replace(str(ID).encode(), ID.hex.encode()),
        ping(uuid4()),
    ],
)
def test_closed_message_contract(bad: bytes) -> None:
    with pytest.raises(InvalidProbe, match="diagnóstico"):
        acknowledge(bad, ID)
