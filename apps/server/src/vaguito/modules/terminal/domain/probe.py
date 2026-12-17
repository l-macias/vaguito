"""Bounded, versioned diagnostic messages. No user or device data."""

import json
from typing import cast
from uuid import UUID


class InvalidProbe(ValueError):
    def __init__(self) -> None:
        super().__init__("Mensaje de diagnóstico inválido.")


def _fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise InvalidProbe()
    return fields


def _encode(kind: str, request_id: UUID) -> bytes:
    if type(request_id) is not UUID or not request_id.int:
        raise InvalidProbe()
    return json.dumps({"v": 1, "type": kind, "id": str(request_id)}, separators=(",", ":")).encode(
        "ascii"
    )


def _check(data: bytes, kind: str, expected: UUID) -> None:
    if type(data) is not bytes or not 1 <= len(data) <= 256:
        raise InvalidProbe()
    try:
        body: object = json.loads(data.decode("utf-8"), object_pairs_hook=_fields)
    except ValueError:
        raise InvalidProbe() from None
    if not isinstance(body, dict):
        raise InvalidProbe()
    body = cast("dict[str, object]", body)
    if set(body) != {"v", "type", "id"}:
        raise InvalidProbe()
    if type(body["v"]) is not int or body["v"] != 1 or body["type"] != kind:
        raise InvalidProbe()
    if type(expected) is not UUID or not expected.int or body["id"] != str(expected):
        raise InvalidProbe()


def ping(request_id: UUID) -> bytes:
    return _encode("ping", request_id)


def acknowledge(data: bytes, expected: UUID) -> bytes:
    _check(data, "ping", expected)
    return _encode("pong", expected)


def verify_reply(data: bytes, expected: UUID) -> None:
    _check(data, "pong", expected)
