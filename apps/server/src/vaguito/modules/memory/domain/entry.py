"""Explicit local facts. Each UUID identifies one exact version."""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

MAX_VALUE_BYTES = 512
MAX_SELECTION = 8


class MemoryProblem(Exception):
    """Safe diagnostics only. Never interpolate input or stored values."""


class MemoryConflict(MemoryProblem):
    """Duplicate key, missing version or concurrent change."""


def validate_key(key: object) -> None:
    if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", key):
        raise MemoryProblem("Usá una clave de 1 a 48 caracteres en minúsculas, números o _.")


def validate_version(version: object) -> None:
    if not isinstance(version, UUID) or not version.int:
        raise MemoryProblem("Versión inválida.")


def validate_selection(versions: tuple[UUID, ...]) -> None:
    if not 1 <= len(versions) <= MAX_SELECTION or len(set(versions)) != len(versions):
        raise MemoryProblem("Seleccioná de uno a ocho recuerdos distintos.")
    for version in versions:
        validate_version(version)


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    key: str
    value: str = field(repr=False)
    updated_at: datetime
    version: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        validate_key(self.key)
        validate_version(self.version)
        if (
            not self.value.strip()
            or not self.value.isprintable()
            or len(self.value.encode("utf-8")) > MAX_VALUE_BYTES
        ):
            raise MemoryProblem("Ingresá una línea de texto de hasta 512 bytes UTF-8.")
        if self.updated_at.utcoffset() is None:
            raise MemoryProblem("Hora sin zona horaria.")
        object.__setattr__(self, "updated_at", self.updated_at.astimezone(UTC))
