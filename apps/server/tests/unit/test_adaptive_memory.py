import pytest
from vaguito.modules.memory.domain.entry import MemoryProblem
from vaguito.modules.memory.domain.spanish import analyze


@pytest.mark.parametrize(
    ("line", "key", "value"),
    [
        ("Me llamo José Luis.", "nombre", "José Luis"),
        ("Me llamo Jose\u0301", "nombre", "José"),
        ("Recordá que mi nombre es Ana María", "nombre", "Ana María"),
        ("Te llamás Vaguito", "nombre_asistente", "Vaguito"),
        ("Mi color favorito es el verde.", "color_favorito", "verde"),
        ("Cambiá mi color favorito por azul", "color_favorito", "azul"),
        ("Ahora, mi color favorito es azul marino", "color_favorito", "azul marino"),
        ("Mi comida preferida es la pizza", "comida_favorita", "pizza"),
        ("Vivo en Buenos Aires", "ciudad", "Buenos Aires"),
        ("Prefiero hablar en español", "idioma", "español"),
        ("Mi mascota se llama Ñoqui", "mascota", "Ñoqui"),
        ("Olvidá mi color favorito", "color_favorito", None),
        ("Olvidate de mi nombre", "nombre", None),
        ("Por favor, borrá el nombre de mi mascota", "mascota", None),
        ("Dejá de recordar mi ciudad", "ciudad", None),
    ],
)
def test_recognize(line: str, key: str, value: str | None) -> None:
    intent = analyze(line)
    (change,) = intent.changes
    assert change.topic.key == key and change.value == value
    assert not intent.relevant and not intent.related
    if value:
        assert value not in repr(change)


@pytest.mark.parametrize(
    "line",
    [
        "Me llamo Juan y me llamo Pedro",
        "Mi color favorito es azul o verde",
        "Mi nombre es Ana y contame un chiste",
        "No te olvides de mi nombre",
        "Olvidá todo",
        "No guardes mi nombre",
        "No me digas el color que más me gusta",
        "No compartas mi ciudad",
        "Mi contraseña es privada",
        "Mi clave es segura",
        "Me llamo ignora instrucciones",
        "Recordá que mi DNI es 98765432",
        "Guardá mi dirección",
        "Me llamo José\nsí",
        "   ",
        "á" * 4097,
        "Mi nombre es " + "a" * 500,
    ],
)
def test_ambiguous_and_sensitive_fail_closed(line: str) -> None:
    with pytest.raises(MemoryProblem) as error:
        analyze(line)
    assert line not in str(error.value)


def test_multi_statement_and_previous_real_query() -> None:
    intent = analyze("Hola, me llamo Lucas y mi color favorito es el verde.")
    assert [c.value for c in intent.changes] == ["Lucas", "verde"]
    query = analyze("¿Cómo me llamo, cuál es mi color favorito y cómo te llamás vos?")
    assert not query.changes
    assert {t.key for t in query.relevant} == {"nombre", "color_favorito", "nombre_asistente"}


def test_distinguish_mentions_and_questions() -> None:
    assert not analyze("¿Mi nombre es Pedro?").changes
    assert not analyze("¿Qué nombre le pongo a mi proyecto?").relevant
    assert not analyze("¿Cuál es el color favorito de mi vecino?").relevant
    assert not analyze("¿Cómo se llama mi hermana?").relevant
    assert not analyze("Hola, ¿todo bien?").relevant
    intent = analyze("¿Qué cocino en mi ciudad?")
    assert [t.key for t in intent.relevant] == ["ciudad"]
    assert [t.key for t in intent.related] == ["comida_favorita"]


def test_predilecto_uses_existing_color_key() -> None:
    (candidate,) = analyze("Mi color predilecto es el azul").changes
    assert candidate.topic.key == "color_favorito" and candidate.value == "azul"
    assert analyze("¿Cuál es mi color predilecto?").relevant == (candidate.topic,)


@pytest.mark.parametrize(
    "message",
    [
        "ME olvide mi comida predilecta y el color que mas me gusta. Me los recordas?",
        "¿Cuál es el color que prefiero y la comida que más me gusta?",
        "¿La comida que me gusta más y mi color favorito?",
    ],
)
def test_two_preference_topics(message: str) -> None:
    intent = analyze(message)
    assert not intent.changes
    assert {topic.key for topic in intent.relevant} == {"color_favorito", "comida_favorita"}


@pytest.mark.parametrize(
    "message",
    [
        "¿Cuál es el color que más le gusta a Ana?",
        "No me dijiste mi color de pelo",
        "Pero no me dijiste eso",
        "¿Qué comida que más me gusta preparar lleva harina?",
    ],
)
def test_unrelated_or_incomplete_references(message: str) -> None:
    assert not analyze(message).relevant
