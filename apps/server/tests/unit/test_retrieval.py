import json

import pytest
from vaguito.modules.memory.domain.entry import MemoryProblem
from vaguito.modules.memory.domain.retrieval import positions, query


@pytest.mark.parametrize(
    "reply",
    [
        "",
        "0,1",
        "1,1",
        "0\n",
        "3,2,1,4",
        "4",
        "1, 2",
        "1|2",
        "uno",
        "-1",
        "01",
        "1\n2",
        "\uff11",
        "1\x1b",
        "99",
        "1,",
    ],
)
def test_reject_invalid_selection(reply: str) -> None:
    with pytest.raises(MemoryProblem):
        positions(reply, 3)


def test_empty_and_relevance_order() -> None:
    assert positions("0", 3) == ()
    assert positions("3,1,2", 3) == (2, 0, 1)
    assert positions("32", 32) == (31,)


def test_bound_catalog_and_quoted_message() -> None:
    text = 'hola "campos": 18'
    assert json.loads(query(("club_futbol", "hobby"), text)) == {
        "campos": {"1": "club_futbol", "2": "hobby"},
        "mensaje": text,
    }
    for keys in [(), ("a", "a"), ("foo|bar",), tuple(f"k{i}" for i in range(33))]:
        with pytest.raises(MemoryProblem):
            query(keys, "hola")
