"""
Untrusted input sent to the API or left in a site cannot stall the server or crash a command.

Defect classes from the audit of 2026-12-10: a YAML alias bomb held
``/v1/cta`` for eight seconds on 355 bytes; a ``ctas.yaml`` written as a list
ended in an AttributeError traceback; ``name: ".."`` made ``/v1/lint``
answer 500; a CTA given as a bare string was dropped without a word; and
``/v1/findable`` audited a nav partial as a page with no head.
"""

from __future__ import annotations

import time
from pathlib import Path

import click
import cta
import pytest
from _mdtext import load_yaml

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from sprezzature_publish.api import app  # noqa: E402

CLIENT = TestClient(app)


def _alias_bomb(levels: int = 7) -> str:
    lines = ['a0: &a0 ["Book a demo today, it is free and short?"]']
    for i in range(1, levels + 1):
        refs = ", ".join([f"*a{i - 1}"] * 10)
        lines.append(f"a{i}: &a{i} [{refs}]")
    return "\n".join(lines) + "\n"


def test_a_yaml_alias_bomb_is_refused_quickly() -> None:
    with pytest.raises(Exception, match="aliases"):
        load_yaml(_alias_bomb())
    started = time.monotonic()
    response = CLIENT.post(
        "/v1/cta", json={"pages": [{"path": "data.yaml", "content": _alias_bomb()}]}
    )
    assert response.status_code == 200
    assert time.monotonic() - started < 2


def test_a_ctas_file_that_is_a_list_says_so(tmp_path: Path) -> None:
    path = tmp_path / "ctas.yaml"
    path.write_text("- primary: https://x.org\n", encoding="utf-8")
    with pytest.raises(click.ClickException, match="not a usable calls-to-action plan"):
        cta.load_ctas(path)


def test_a_cta_given_as_a_bare_url_is_kept() -> None:
    plan = cta.plan_from_dict({"primary": "https://calendly.com/acme/demo"})
    assert [c.url for c in plan.ctas] == ["https://calendly.com/acme/demo"]
    body = CLIENT.post(
        "/v1/cta",
        json={
            "pages": [{"path": "index.html", "content": "<html><body>Hi</body></html>"}],
            "ctas": {"primary": "https://calendly.com/acme/demo"},
        },
    ).json()
    assert "note" not in body
    empty = CLIENT.post(
        "/v1/cta",
        json={
            "pages": [{"path": "index.html", "content": "<html><body>Hi</body></html>"}],
            "ctas": {"organization": "Acme"},
        },
    ).json()
    assert "note" in empty


@pytest.mark.parametrize("name", ["", "..", "."])
def test_a_lint_name_that_is_no_file_name_still_lints(name: str) -> None:
    response = CLIENT.post("/v1/lint", json={"markdown": "# T\n", "name": name})
    assert response.status_code == 200


def test_findable_over_http_skips_a_partial_as_the_command_does() -> None:
    pages = [
        {"path": "partials/nav.html", "content": '<nav><a href="/">Home</a></nav>'},
        {
            "path": "index.html",
            "content": '<!doctype html><html lang="en"><head><title>Home</title></head>'
            "<body><h1>Home</h1></body></html>",
        },
    ]
    findings = CLIENT.post("/v1/findable", json={"pages": pages}).json()["findings"]
    assert not any("nav.html" in str(f) and "SITE000" in str(f) for f in findings)
