"""
test_page_speed: the first-paint rules of ``scripts/_speed.py`` (``SITE020``
to ``SITE024``), read through ``audit_site``.

Each rule comes from a measurement on deraison.ai on 2026-12-30, on a slow
4G phone (1.6 Mbit/s, 150 ms RTT, cold cache): the Tailwind Play CDN plus
Google Fonts held first paint near 7 s; images in a closed menu competed
with the hero; ``@font-face`` without ``font-display`` hid the text for up
to 3 s. Every rule has a page that trips it and a page that must not.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from pathlib import Path

import _speed as sp
import audit_site as au

HEAD = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Example</title>
{head}
</head>
<body>
{body}
</body>
</html>
"""

HERO = '<img src="hero.webp" alt="" width="1200" height="600" fetchpriority="high">'


def page(head: str = "", body: str = HERO) -> str:
    """A small document with ``head`` and ``body`` spliced in."""
    return HEAD.format(head=head, body=body)


def speed(text: str) -> list[au.Finding]:
    """The speed findings of one page, as the audit reports them."""
    found = au.audit_page("p.html", au.scan_page(text), have_base_url=True)
    return [f for f in found if f.rule in sp.RULES]


def rules(text: str) -> set[str]:
    return {f.rule for f in speed(text)}


# ── SITE020: the Tailwind Play CDN ─────────────────────────────────────────


def test_the_play_cdn_is_reported_with_its_line():
    text = page('  <script src="https://cdn.tailwindcss.com"></script>')
    found = [f for f in speed(text) if f.rule == "SITE020"]
    assert len(found) == 1 and found[0].line == 6
    assert found[0].severity == au.WARNING


def test_a_compiled_sheet_is_not_the_play_cdn():
    assert "SITE020" not in rules(page('  <link rel="stylesheet" href="/tailwind.css">'))


# ── SITE021: Google Fonts CSS ──────────────────────────────────────────────


def test_a_google_fonts_stylesheet_is_reported():
    link = '  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto">'
    assert "SITE021" in rules(page(link))


def test_a_google_fonts_import_in_a_style_block_is_reported():
    style = "  <style>@import url('https://fonts.googleapis.com/css2?family=Roboto');</style>"
    assert "SITE021" in rules(page(style))


def test_a_preconnect_alone_is_not_a_stylesheet():
    assert "SITE021" not in rules(
        page('  <link rel="preconnect" href="https://fonts.googleapis.com">')
    )


def test_the_remedy_never_suggests_a_font_preload():
    """Preloading body fonts delayed first paint by 200 to 700 ms: not a fix."""
    link = '  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto">'
    (finding,) = [f for f in speed(page(link)) if f.rule == "SITE021"]
    assert "preload" not in (finding.message + finding.remedy).lower()


# ── SITE022: @font-face without font-display ───────────────────────────────


def test_a_font_face_without_font_display_is_reported():
    style = "  <style>@font-face { font-family: X; src: url(x.woff2); }</style>"
    assert "SITE022" in rules(page(style))


def test_a_font_face_that_swaps_is_quiet():
    style = "  <style>@font-face { font-family: X; font-display: swap; src: url(x.woff2); }</style>"
    assert "SITE022" not in rules(page(style))


def test_a_linked_local_stylesheet_is_read_once(tmp_path: Path):
    (tmp_path / "fonts.css").write_text("@font-face { font-family: X; src: url(x.woff2); }\n")
    for name in ("a.html", "b.html"):
        (tmp_path / name).write_text(page('  <link rel="stylesheet" href="fonts.css">'))
    found = sp.audit_linked_font_faces(sorted(tmp_path.glob("*.html")))
    assert [f.rule for f in found] == ["SITE022"]
    assert found[0].path.endswith("fonts.css")


def test_a_remote_or_missing_stylesheet_is_skipped(tmp_path: Path):
    links = '  <link rel="stylesheet" href="https://cdn.example/x.css">\n  <link rel="stylesheet" href="gone.css">'
    (tmp_path / "a.html").write_text(page(links))
    assert sp.audit_linked_font_faces([tmp_path / "a.html"]) == []


# ── SITE023: the hero image ────────────────────────────────────────────────


def test_a_complete_hero_is_quiet():
    assert "SITE023" not in rules(page())


def test_a_hero_without_priority_or_size_is_reported():
    (finding,) = [
        f for f in speed(page(body='<img src="hero.webp" alt="">')) if f.rule == "SITE023"
    ]
    assert "fetchpriority" in finding.message and "width" in finding.message


def test_a_lazy_hero_is_reported():
    body = HERO.replace(">", ' loading="lazy">')
    assert "SITE023" in rules(page(body=body))


def test_the_hero_is_not_the_logo_in_the_header_or_the_menu():
    body = (
        '<header><img src="logo.svg" alt="Acme" width="32" height="32"></header>\n'
        '<nav><img src="icon.png" alt="" width="20" height="20" loading="lazy"></nav>\n'
        f"<main>{HERO}</main>"
    )
    assert "SITE023" not in rules(page(body=body))


def test_a_page_with_no_image_has_no_hero_to_report():
    assert not rules(page(body="<p>Text only.</p>"))


# ── SITE024: images past the first screen, or in a menu ───────────────────


def _img(n: int, extra: str = "") -> str:
    return f'<img src="p{n}.webp" alt="" width="400" height="300"{extra}>'


def test_images_after_the_first_screen_must_be_lazy():
    body = HERO + "".join(_img(n) for n in range(1, 6))
    (finding,) = [f for f in speed(page(body=body)) if f.rule == "SITE024"]
    eager = 6 - sp.FIRST_SCREEN_IMAGES
    assert f"{eager} image" in finding.message


def test_lazy_images_after_the_first_screen_are_quiet():
    body = HERO + "".join(_img(n, ' loading="lazy"') for n in range(1, 6))
    assert "SITE024" not in rules(page(body=body))


def test_a_menu_image_must_be_lazy_even_on_the_first_screen():
    body = f"<nav><details><summary>Menu</summary>{_img(1)}</details></nav>{HERO}"
    assert "SITE024" in rules(page(body=body))


def test_an_open_menu_is_on_the_first_screen():
    body = f"<details open><summary>Menu</summary>{_img(1)}</details>{HERO}"
    assert "SITE024" not in rules(page(body=body))


def test_a_logo_in_a_visible_nav_is_on_the_first_screen():
    body = (
        f'<header><nav><img src="logo.png" alt="Acme" width="28" height="28"></nav></header>{HERO}'
    )
    assert not rules(page(body=body))


def test_an_image_in_noscript_is_not_counted():
    body = HERO + "<noscript>" + "".join(_img(n) for n in range(1, 6)) + "</noscript>"
    assert "SITE024" not in rules(page(body=body))


# ── Order and wiring ───────────────────────────────────────────────────────


def test_the_speed_rules_come_after_the_head_rules():
    text = page('  <script src="https://cdn.tailwindcss.com"></script>', body="<img src=x.png>")
    ids = [f.rule for f in au.audit_page("p.html", au.scan_page(text), have_base_url=True)]
    first_speed = min(i for i, r in enumerate(ids) if r in sp.RULES)
    assert all(r not in sp.RULES for r in ids[:first_speed])
    assert [r for r in ids if r in sp.RULES] == sorted(r for r in ids if r in sp.RULES)


def test_the_command_reads_the_linked_stylesheets(tmp_path: Path):
    (tmp_path / "fonts.css").write_text("@font-face { font-family: X; src: url(x.woff2); }\n")
    (tmp_path / "index.html").write_text(page('  <link rel="stylesheet" href="fonts.css">'))
    from click.testing import CliRunner

    result = CliRunner().invoke(au.audit, [str(tmp_path)])
    assert "SITE022" in result.output and "fonts.css" in result.output
