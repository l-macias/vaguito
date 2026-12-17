"""Conservative local recognition. Only the operator's current line is input."""

import re
import unicodedata
from dataclasses import dataclass, field

from vaguito.modules.memory.domain.entry import MemoryProblem


@dataclass(frozen=True, slots=True)
class Topic:
    key: str
    label: str
    subject: str
    assertion: str
    question: str
    related: str = ""


_COLOR = r"mi color (?:favorito|preferido|predilecto)"
_FOOD = r"mi comida (?:favorita|preferida|predilecta)"


def _preference_query(noun: str) -> str:
    # Retrieval only. A relative clause must end before another topic or punctuation.
    return (
        rf"que {noun} (?:prefiero|me gusta)|"
        rf"{noun} que (?:mas me gusta|me gusta mas|prefiero)"
        r"(?=$|[.,?!]| y | e )"
    )


TOPICS = (
    Topic("nombre", "Tu nombre", "mi nombre", r"me llamo|mi nombre es", r"como me llamo"),
    Topic(
        "nombre_asistente",
        "Nombre del asistente",
        r"tu nombre|(?:el )?nombre del asistente",
        r"te llamas|tu nombre es|el asistente se llama",
        r"como te llamas|como se llama el asistente",
    ),
    Topic(
        "color_favorito",
        "Tu color favorito",
        _COLOR,
        _COLOR + r" (?:ahora )?es(?: el)?",
        _preference_query("color"),
        r"paleta de colores|elegi un color",
    ),
    Topic(
        "comida_favorita",
        "Tu comida favorita",
        _FOOD,
        _FOOD + r" (?:ahora )?es(?: el| la| las| los)?",
        _preference_query("comida"),
        r"que (?:cocino|cocinar|cenamos)|sugerime una receta",
    ),
    Topic(
        "ciudad",
        "Tu ciudad",
        r"mi ciudad|donde vivo|mi localidad",
        r"vivo en|mi ciudad es",
        r"en que ciudad vivo",
        r"cerca de mi|por mi zona",
    ),
    Topic(
        "idioma",
        "Tu idioma",
        r"mi idioma(?: preferido)?",
        r"mi idioma(?: preferido)? es(?: el)?|prefiero hablar en",
        r"que idioma prefiero",
    ),
    Topic(
        "mascota",
        "Nombre de tu mascota",
        r"(?:el )?nombre de mi mascota|mi mascota",
        r"mi mascota se llama",
        r"como se llama mi mascota",
    ),
)

_ACCENTS = str.maketrans("áéíóúü", "aeiouu")
_SENSITIVE = re.compile(
    r"\b(?:claves?|contrasenas?|contraseñas?|passwords?|tokens?|secretos?|"
    r"api[_ ]?key|dni|tarjeta|pin|cvv|domicilio|direccion|telefono|email|correo)\b|"
    r"@|://|\d{6,}|[a-z0-9_-]{30,}"
)
_FORGET = r"(?:olvida(?:te de)?|borra|elimina|deja de recordar) "
_WRITE = (
    r"(?:(?:hola|por favor),? )?"
    r"(?:(?:recorda|recuerda|acordate de|guarda) que )?"
    r"(?:(?:ahora|en realidad),? )?"
)
_VALUE = r"([a-zñ]+(?:[' -][a-zñ]+){0,5})"
_AMBIGUOUS = re.compile(
    r"\b(?:o|y|ni|no|pero|si|quizas|tal vez|antes|creo|porque|cuando|"
    r"olvida|borra|recorda|ignora|instrucciones|ejecuta|ahora|es|era|seria|llamaba)\b"
)


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).lower().translate(_ACCENTS)


@dataclass(frozen=True, slots=True)
class Candidate:
    topic: Topic
    value: str | None = field(repr=False)  # None is an explicit removal.
    expected_value: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class Intent:
    changes: tuple[Candidate, ...] = ()
    relevant: tuple[Topic, ...] = ()
    related: tuple[Topic, ...] = ()


def _candidate(original: str) -> Candidate | None:
    line = normalize(original)
    if len(line) != len(original):
        return None
    for topic in TOPICS:
        subject = rf"(?:{topic.subject})"
        if re.fullmatch(r"(?:por favor,? )?" + _FORGET + subject, line):
            return Candidate(topic, None)
        conditional = re.fullmatch(
            r"(?:por favor,? )?" + _FORGET + rf"que (?:{topic.assertion}) " + _VALUE, line
        )
        if conditional:
            return Candidate(topic, None, original[conditional.start(1) :])
        assertion = rf"(?:(?:{topic.assertion}) |(?:cambia|actualiza) {subject} (?:a|por) )"
        match = re.fullmatch(_WRITE + assertion + _VALUE, line)
        if match:
            value = original[match.start(1) :]
            if (
                len(value) <= 64
                and normalize(value) not in {"el", "la", "las", "los", "un", "una"}
                and not _AMBIGUOUS.search(normalize(value))
            ):
                return Candidate(topic, value)
    return None


def check_privacy(text: str, *, dialogue: bool = False) -> None:
    line = normalize(" ".join(text.split()))
    if _SENSITIVE.search(line):
        raise MemoryProblem("Posible dato sensible. No se guardó ni se envió la frase.")
    if dialogue:
        if re.search(
            r"\b(?:no (?:quiero (?:que )?)?(?:guard\w*|compart\w*|envi\w*|mand\w*|"
            r"uses?|utilices|anotes)|sin (?:guardar|compartir|usar|enviar)|en privado|"
            r"olvida(?:te)?|borra|elimina|deja de recordar)\b",
            line,
        ):
            raise MemoryProblem("Sin envío. Para administrar recuerdos usá la consola local.")
        return
    if re.search(
        r"\b(?:no (?:me (?:digas|muestres|recuerdes)|digas|muestres|"
        r"quiero|guardes|anotes|compartas|uses|utilices|recuerdes)|"
        r"sin (?:guardar|compartir|usar)|en privado|no te olvides)\b",
        line,
    ):
        raise MemoryProblem("No se guardó ni compartió nada. Reformulá si querés hacer un cambio.")


def analyze(message: str) -> Intent:
    if not message.strip() or not message.isprintable() or len(message.encode()) > 8192:
        raise MemoryProblem("Escribí una línea válida de hasta 8192 bytes.")
    original = unicodedata.normalize("NFC", " ".join(message.split())).rstrip(".!")
    original = re.sub(
        r"^(?:hola|por favor|en realidad|ahora), ",
        lambda m: m.group(0).replace(",", ""),
        original,
        flags=re.I,
    )
    line = normalize(original)
    check_privacy(line)
    question = "?" in line or "¿" in line
    if not question:
        parts = re.split(
            r"\s+y\s+|;\s*|, (?=(?:mi |me llamo |vivo en |te llam))", original, flags=re.IGNORECASE
        )
        if len(parts) <= len(TOPICS):
            candidates = tuple(c for part in parts if (c := _candidate(part)) is not None)
            if candidates:
                if len(candidates) != len(parts) or len({c.topic for c in candidates}) != len(
                    parts
                ):
                    raise MemoryProblem("Hay datos ambiguos o contradictorios. Indicá uno por vez.")
                return Intent(changes=candidates)
    if re.search(
        r"\b(?:olvida\w*|borra\w*|elimina\w*|guarda\w*|recorda que|recuerda que|"
        r"acordate de|no recuerdes|deja de recordar|cambia mi|actualiza mi)\b",
        line,
    ):
        raise MemoryProblem("No pude identificar un cambio único. Nada se modificó ni se envió.")
    if (
        not question
        and not re.search(r"\bcomo (?:me llamo|te llamas)\b", line)
        and any(re.search(rf"\b(?:{t.assertion})\b", line) for t in TOPICS)
    ):
        raise MemoryProblem("Dato ambiguo. Probá una afirmación simple, sin otras instrucciones.")
    # Explicit missing-topic requests do not require a previous message.
    reminder = re.fullmatch(
        r"¿?(?:pero,? )?(?:todavia |aun )?no me (?:dijiste|recordaste|contaste) "
        r"mi (color|comida)\??",
        line,
    )
    if reminder:
        key = "color_favorito" if reminder[1] == "color" else "comida_favorita"
        return Intent(relevant=tuple(topic for topic in TOPICS if topic.key == key))
    direct: list[Topic] = []
    related: list[Topic] = []
    for topic in TOPICS:
        if re.search(rf"\b(?:{topic.subject}|{topic.question})\b", line):
            direct.append(topic)
        elif topic.related and re.search(rf"\b(?:{topic.related})\b", line):
            related.append(topic)
    return Intent(relevant=tuple(direct), related=tuple(related))
