"""
The audit reads a page's head the way a browser does, and --fix touches only what it owns.

Defect classes from the audit of 2026-12-10: an inline SVG's ``<title>``
joined to the page title ("HomeLogo", then copied into og:title); a site's
own ``head.html`` partial copied line by line into every page, stylesheets
and trackers included; ``rel="alternate icon"`` reported as no favicon; and
a folk GEO tag written ``content=`` first that no ``--fix`` ever removed.
"""

from __future__ import annotations

from pathlib import Path

import audit_site as au


def test_an_svg_title_is_not_the_page_title() -> None:
    page = (
        "<!doctype html><html><head><title>Home</title></head><body>"
        "<svg><title>Logo</title></svg><title>Late</title></body></html>"
    )
    assert au.scan_page(page).title == "Home"


def test_only_icon_links_come_from_a_head_partial(tmp_path: Path) -> None:
    (tmp_path / "head.html").write_text(
        '<link rel="icon" href="/favicon.svg" type="image/svg+xml">\n'
        '<link rel="stylesheet" href="/admin.css">\n'
        '<link rel="preconnect" href="https://tracker.example">\n'
        '<link rel="manifest" href="/site.webmanifest">\n',
        encoding="utf-8",
    )
    facts = au.scan_page("<!doctype html><html><head><title>T</title></head></html>")
    lines = au.icon_head_lines(tmp_path, facts)
    assert any("favicon.svg" in ln for ln in lines)
    assert any("manifest" in ln for ln in lines)
    assert not any("stylesheet" in ln or "preconnect" in ln for ln in lines)


def test_alternate_icon_is_a_favicon() -> None:
    facts = au.scan_page(
        '<!doctype html><html lang="en"><head><title>T</title>'
        '<link rel="alternate icon" href="/favicon.ico"></head></html>'
    )
    rules = {f.rule for f in au.audit_page("p.html", facts, have_base_url=False)}
    assert "SITE013" not in rules


def test_a_folk_tag_is_removed_whatever_its_attribute_order() -> None:
    page = (
        '<!doctype html><html lang="en"><head><title>T</title>\n'
        '  <meta content="yes" name="ai-content">\n'
        "  <meta name=ai-overview-priority content=high>\n"
        "</head></html>"
    )
    facts = au.scan_page(page)
    assert len(facts.folk_tags) == 2
    fixed = au.apply_fix(page, facts, [], "")
    assert "ai-content" not in fixed and "ai-overview-priority" not in fixed
    assert au.scan_page(fixed).folk_tags == []


def test_a_relative_share_url_is_reported() -> None:
    facts = au.scan_page(
        '<!doctype html><html lang="en"><head><title>T</title>'
        '<link rel="canonical" href="/about"><meta property="og:image" content="img/card.png">'
        "</head></html>"
    )
    found = [f for f in au.audit_page("p.html", facts, have_base_url=True) if f.rule == "SITE017"]
    assert len(found) == 2


def test_a_relative_og_image_flag_is_resolved_against_the_origin() -> None:
    facts = au.scan_page("<!doctype html><html><head><title>T</title></head></html>")
    lines = au.plan_insertions(
        facts,
        root=Path("."),
        page_rel=Path("index.html"),
        base_url="https://ex.com",
        theme_color="",
        og_image="card.png",
    )
    assert any('content="https://ex.com/card.png"' in ln for ln in lines)


def test_a_page_without_a_head_tag_still_has_a_head() -> None:
    page = "<!doctype html><html lang=en><title>X</title><body><p>Hi</p></body></html>"
    facts = au.scan_page(page)
    assert "SITE000" not in {f.rule for f in au.audit_page("p.html", facts, have_base_url=True)}
    fixed = au.apply_fix(page, facts, ['<meta name="x" content="y">'], "")
    assert fixed.index('<meta name="x"') < fixed.index("<body")
