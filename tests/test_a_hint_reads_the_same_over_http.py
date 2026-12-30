"""
test_a_hint_reads_the_same_over_http — one parser for a hint, file or route.

``/v1/faq`` parsed its ``hints`` by hand: a different split from
``faq.read_hints``, no ``?`` added, short lines kept, and a superscript
count (``"Is Acme free,²"``) that passed ``isdigit()`` before ``int()``
raised, a 500. Both now go through ``faq.parse_hint``.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import faq
import pytest

LINES = [
    "Does Acme work offline?,40",
    "hello",
    "Is Acme free,12",
    "Is Acme really free;7",
    '"Can I self-host Acme?"\t3',
    "Is Acme free for schools,²",
    "# a comment line",
]


def test_parse_hint_reads_a_line_as_read_hints_does(tmp_path):
    hints = tmp_path / "q.csv"
    hints.write_text("\n".join(LINES) + "\n", encoding="utf-8")
    from_file = [(q.text, q.count) for q in faq.read_hints(hints)]
    one_by_one = [(q.text, q.count) for q in map(faq.parse_hint, LINES) if q is not None]
    assert one_by_one == from_file


def test_a_superscript_count_is_part_of_the_question_not_a_crash():
    q = faq.parse_hint("Is Acme free for schools,²")
    assert q is not None
    assert q.count == 0


def test_the_faq_route_reads_hints_through_parse_hint():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from sprezzature_publish.api import app

    page = {
        "path": "index.html",
        "content": "<html lang='en'><body><main><h1>Acme</h1>"
        "<p>Acme is free and open source.</p></main></body></html>",
    }
    response = TestClient(app).post(
        "/v1/faq",
        json={
            "pages": [page],
            "llm": False,
            "hints": ["Is Acme free,12", "Is Acme free for schools,²"],
        },
    )
    assert response.status_code == 200
    asked = [i["question"] for i in response.json()["items"]] + [
        g["question"] for g in response.json()["gaps"]
    ]
    assert "Is Acme free?" in asked
