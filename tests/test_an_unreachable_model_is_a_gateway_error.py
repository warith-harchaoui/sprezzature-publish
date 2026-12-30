"""
test_an_unreachable_model_is_a_gateway_error — rewrite raises, callers decide.

``plain_language.rewrite`` used to call ``sys.exit(2)`` when the model server
could not be reached. The command line wants that exit code; the HTTP route
does not, and ``SystemExit`` went straight through FastAPI and killed the
request. The library now raises ``RuntimeError``: the command still exits 2,
the route answers 502.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import io
import sys

import pytest
from sprezzature_publish_scripts import plain_language as pl


def _refuse(*_args, **_kwargs):
    raise RuntimeError("connection refused")


@pytest.fixture
def unreachable(tmp_path, monkeypatch):
    monkeypatch.setattr(pl, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(pl, "NO_CACHE", True)
    monkeypatch.setattr(pl, "_llm_chat", _refuse)


def test_rewrite_raises_a_runtime_error_rather_than_exiting(unreachable):
    with pytest.raises(RuntimeError):
        pl.rewrite("Boost your productivity", lang="en", model="m")


def test_the_command_still_exits_two(unreachable, monkeypatch, capsys):
    fake_stdin = io.StringIO("Boost your productivity")
    fake_stdin.isatty = lambda: False  # type: ignore[assignment]
    monkeypatch.setattr(sys, "stdin", fake_stdin)
    assert pl.main([]) == 2
    assert capsys.readouterr().err.strip()


def test_the_plain_route_answers_502(unreachable):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from sprezzature_publish.api import app

    response = TestClient(app).post("/v1/plain", json={"text": "Boost your productivity"})
    assert response.status_code == 502
    assert response.json()["detail"]
