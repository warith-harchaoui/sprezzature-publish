"""
FIND010 and FIND011: a declared CTA that a reader sees, and whose label says what it does.

Each rule gets the page it exists to catch and the nearest page that is a
choice: a header button heavier than a body link (the header is every
page's), a vague link that is not a CTA, a page that is no money page.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import findable as fd
import pytest
from _content import read_site
from cta import CtaPlan, CtaSpec

DEMO = "https://calendly.com/acme/demo"
PLAN = CtaPlan(
    offer="Local captions.",
    organization="Acme",
    ctas=[
        CtaSpec("Book a demo", DEMO, "", "decide", True),
        CtaSpec("Install", "https://pypi.org/project/acme/", "", "evaluate"),
    ],
)

FILLED = "bg-blue-600 px-4 py-2 rounded text-white"
PAGE = """<!doctype html><html lang="en"><head><title>Acme</title></head>
<body><header>{header}</header><main><h1>Acme writes captions</h1>
<p>Acme writes captions in 3 minutes for an hour of audio.</p>
{body}
</main></body></html>
"""


def _rules(tmp_path, body, header="<a href='/'>Acme</a>", name="index.html"):
    (tmp_path / name).write_text(PAGE.format(header=header, body=body), encoding="utf-8")
    report = fd.findable(read_site(tmp_path), PLAN, root=tmp_path)
    return [t.finding for t in report.findings if t.finding.rule in ("FIND010", "FIND011")]


# ── FIND010 the primary CTA is outranked ───────────────────────────────────


def test_a_primary_cta_lighter_than_another_body_action_is_reported(tmp_path):
    body = (
        f'<a href="{DEMO}">Book a demo</a>'
        f'<a href="/newsletter" class="{FILLED}">Join the newsletter</a>'
    )
    found = _rules(tmp_path, body)
    assert [f.rule for f in found] == ["FIND010"]
    assert "Join the newsletter" in found[0].message
    assert "a text link" in found[0].message


@pytest.mark.parametrize(
    "body",
    [
        f'<a href="{DEMO}" class="{FILLED}">Book a demo</a><a href="/blog">Read the blog</a>',
        f'<a href="{DEMO}" class="{FILLED}">Book a demo</a>'
        f'<a href="/pricing" class="{FILLED}">See the prices</a>',
        f'<a href="{DEMO}">Book a demo</a><a href="/blog">Read the blog</a>',
    ],
    ids=["heaviest", "tied", "all-links"],
)
def test_a_primary_cta_as_heavy_as_any_body_action_is_left_alone(tmp_path, body):
    assert "FIND010" not in [f.rule for f in _rules(tmp_path, body)]


def test_a_heavier_button_in_the_header_does_not_outrank_the_body(tmp_path):
    header = f'<a href="/" class="{FILLED}">Sign in</a>'
    body = f'<a href="{DEMO}" class="border px-4 py-2 rounded">Book a demo</a>'
    assert "FIND010" not in [f.rule for f in _rules(tmp_path, body, header)]


# ── FIND011 the CTA's label names no action ────────────────────────────────


@pytest.mark.parametrize(
    "label",
    [
        "Learn more",
        "Submit",
        "En savoir plus",
        "Click here to book",
        "Découvrez la démo",
    ],
)
def test_a_cta_whose_label_names_no_action_is_reported(tmp_path, label):
    body = f'<a href="{DEMO}" class="{FILLED}">{label}</a>'
    assert [f.rule for f in _rules(tmp_path, body)] == ["FIND011"]


@pytest.mark.parametrize("label", ["Book a demo", "Réserver une démo", "Book a 20-minute call"])
def test_a_cta_that_names_its_action_is_left_alone(tmp_path, label):
    body = f'<a href="{DEMO}" class="{FILLED}">{label}</a>'
    assert _rules(tmp_path, body) == []


def test_a_vague_link_that_is_no_cta_is_left_to_sprezzature_ui(tmp_path):
    body = f'<a href="{DEMO}" class="{FILLED}">Book a demo</a><a href="/blog">Learn more</a>'
    assert _rules(tmp_path, body) == []


def test_a_page_that_is_no_money_page_is_not_read(tmp_path):
    (tmp_path / "index.html").write_text(
        PAGE.format(header="", body=f'<a href="{DEMO}" class="{FILLED}">Book a demo</a>'),
        encoding="utf-8",
    )
    found = _rules(tmp_path, '<a href="/elsewhere" class="x">Learn more</a>', name="post.html")
    assert [f for f in found if f.path == "post.html"] == []


def test_both_rules_serve_every_goal():
    assert fd.GOALS["FIND010"] == fd.GOALS["FIND011"] == fd.ALL
