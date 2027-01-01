"""
test_geo_levers — the three levers AGGARWAL et al. measured, counted one by one.

"This page has a fact" was one yes or no, so a page of unsourced figures
passed, and a link to the booking calendar counted as a cited source.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import findable as fd
from _content import read_site
from _geo_levers import read_levers
from cta import CtaPlan, CtaSpec

CTA = "https://calendly.com/acme/demo"
PLAN = CtaPlan(
    offer="Captions.", organization="Acme", ctas=[CtaSpec("Book a demo", CTA, "", "decide", True)]
)

PAGE = """<!doctype html><html lang="en"><head><title>Acme</title></head><body>
<header><a href="https://github.com/acme">GitHub</a></header>
<main><h1>Acme</h1>{body}<a href="{cta}">Book a demo</a></main></body></html>"""


def report(tmp_path, body: str) -> fd.Report:
    (tmp_path / "index.html").write_text(PAGE.format(body=body, cta=CTA), encoding="utf-8")
    return fd.findable(read_site(tmp_path), PLAN, root=tmp_path)


def advice(result: fd.Report) -> list[str]:
    return [t.finding.message for t in result.findings if t.finding.rule == "FIND006"]


def test_the_booking_link_is_not_a_cited_source(tmp_path):
    [message] = advice(report(tmp_path, "<p>Acme writes captions.</p>"))
    assert message.startswith("No number, quotation or cited source")


def test_figures_nobody_can_check_are_advised_to_name_their_source(tmp_path):
    [message] = advice(report(tmp_path, "<p>Acme is 42 % faster for 1,885 teams.</p>"))
    assert message.startswith("2 numbers and no cited source")


def test_a_figure_beside_its_source_needs_no_advice(tmp_path):
    body = '<p>Captions help 69 % of viewers (<a href="https://example.edu/study">a 2019 study</a>).</p>'
    assert advice(report(tmp_path, body)) == []


def test_each_lever_is_counted(tmp_path):
    body = (
        '<p>Captions help 69 % of viewers (<a href="https://example.edu/study">a study</a>).</p>'
        "<p>Acme serves 250 teams.</p>"
        "<p>“I stopped typing my minutes the day we installed it”, says a clerk.</p>"
    )
    result = report(tmp_path, body)
    assert result.levers["index.html"].as_dict() == {
        "numbers": 2,
        "sourced_numbers": 1,
        "quotations": 1,
        "sources": 1,
    }
    text = fd.render_text(result)
    assert "index.html: 2 numbers (1 beside a source), 1 quotation, 1 cited source" in text


def test_a_page_with_no_money_has_no_levers(tmp_path):
    (tmp_path / "post.html").write_text("<html><body><main><p>42 % more.</p></main></body></html>")
    assert set(report(tmp_path, "<p>Hello.</p>").levers) == {"index.html"}


def test_a_source_line_under_the_figure_counts_as_beside_it(tmp_path):
    (tmp_path / "index.html").write_text(
        PAGE.format(
            body='<p>Captions help 69 % of viewers.</p><p>Source: <a href="https://example.edu/s">a study</a></p>',
            cta=CTA,
        ),
        encoding="utf-8",
    )
    [page] = read_site(tmp_path)
    assert read_levers(page, PLAN).sourced_numbers == 1


def test_a_price_and_a_year_ask_for_no_source(tmp_path):
    assert (
        advice(report(tmp_path, "<p>Pro costs 25 € a month, or $250 a year, since 2024.</p>")) == []
    )
