"""
sitemap.xml, the Atom feed and llms.txt hold to their specifications on a hostile site.

Each test is named after a defect class found on 2026-12-10 by running
``site_indexes`` over a folder with accents and spaces in its names, a control
character in a title, an HTML page whose description holds an apostrophe, and
a build output beside its Markdown sources.
"""

from __future__ import annotations

import xml.dom.minidom
import xml.etree.ElementTree as ET
from pathlib import Path

import changelog_feed
import site_indexes as si

ATOM = "{http://www.w3.org/2005/Atom}"


def _post() -> list[tuple[Path, str, str, str]]:
    return [(Path("blog/a.md"), "A \x01 title", "2026-06-19T12:00:00Z", "Sum\x0bmary")]


def test_a_control_character_leaves_the_xml_well_formed() -> None:
    """U+0001 in a title made the whole feed unparseable; it is dropped now."""
    for body in (
        si.render_atom("https://x.org", "https://x.org/feed.atom", "F", _post()),
        si.render_rss("https://x.org", "F", "D", _post()),
        si.render_sitemap("https://x.org", [(Path("a\x02b.html"), "2026-01-01")]),
    ):
        xml.dom.minidom.parseString(body.encode("utf-8"))


def test_the_sitemap_namespace_is_the_default_one() -> None:
    """No ``ns0:`` prefix, whatever was rendered before in the same process."""
    si.render_atom("https://x.org", "https://x.org/feed.atom", "F", _post())
    body = si.render_sitemap("https://x.org", [(Path("a.html"), "2026-01-01")])
    assert "<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">" in body
    assert "ns0" not in body
    assert body.startswith('<?xml version="1.0" encoding="UTF-8"?>')


def test_a_url_is_percent_encoded() -> None:
    """Spaces and accents are encoded, ``:`` is not read as a scheme, ``%`` stays."""
    assert (
        si._format_url("https://x.org/s", Path("sous dossier/été 2026.html"))
        == "https://x.org/s/sous%20dossier/%C3%A9t%C3%A9%202026.html"
    )
    assert si._format_url("https://x.org", Path("a:b.html")) == "https://x.org/a%3Ab.html"
    assert si._format_url("https://x.org", Path("a%20b.html")) == "https://x.org/a%20b.html"


def test_the_feed_id_does_not_change_between_builds(tmp_path: Path) -> None:
    """RFC 4287: an id is permanent. It carried the build date until 2026-12-10."""
    (tmp_path / "blog").mkdir()
    (tmp_path / "blog" / "post.md").write_text("# Post\n\nBody.\n", encoding="utf-8")
    out = tmp_path / "out"
    assert si.main(["--root", str(tmp_path), "--base-url", "https://x.org", "--out", str(out)]) == 0
    root = ET.fromstring((out / "feed.atom").read_text(encoding="utf-8"))
    assert root.find(f"{ATOM}id").text == "https://x.org/feed.atom"  # type: ignore[union-attr]


def test_the_changelog_feed_id_does_not_change_between_builds(tmp_path: Path, monkeypatch) -> None:
    captured: dict[str, str] = {}

    def fake_render_atom(*args, **kwargs):  # type: ignore[no-untyped-def]
        captured["feed_id"] = kwargs["feed_id"]
        return '<?xml version="1.0" encoding="UTF-8"?>\n<feed/>\n'

    monkeypatch.setattr(changelog_feed, "render_atom", fake_render_atom)
    changelog_feed.main(
        ["--repos-root", str(tmp_path), "--out", str(tmp_path / "o"), "--base-url", "https://x.org"]
    )
    assert captured["feed_id"] == "https://x.org/feed.atom"


def test_an_atom_feed_names_its_author() -> None:
    """RFC 4287 4.1.1: an author on the feed or on every entry, else invalid."""
    root = ET.fromstring(si.render_atom("https://x.org", "https://x.org/f", "Feed", _post()))
    name = root.find(f"{ATOM}author/{ATOM}name")
    assert name is not None and name.text == "Feed"


def test_an_html_description_survives_its_apostrophe(tmp_path: Path) -> None:
    """``content="L'équipe…"`` was cut to ``L``; attribute order no longer matters."""
    page = tmp_path / "p.html"
    page.write_text(
        '<TITLE>A &amp; B</TITLE><meta content="L\'équipe dit oui" name="description">',
        encoding="utf-8",
    )
    assert si._read_description(page) == "L'équipe dit oui"
    # Unescaped once, so the feed escapes it once: no "A &amp;amp; B".
    assert si._read_title(page) == "A & B"


def test_a_markdown_description_is_plain_words(tmp_path: Path) -> None:
    page = tmp_path / "p.md"
    page.write_text("# T\n\nL'équipe **gras** et [lien](autre.md).\n", encoding="utf-8")
    assert si._read_description(page) == "L'équipe gras et lien."


def test_lastmod_is_the_day_the_page_changed(tmp_path: Path) -> None:
    """Not the day of the build, which tells a crawler nothing."""
    import os

    (tmp_path / "old.html").write_text("<title>Old</title>", encoding="utf-8")
    os.utime(tmp_path / "old.html", (1_600_000_000, 1_600_000_000))  # 2020-09-13
    out = tmp_path / "out"
    si.main(["--root", str(tmp_path), "--base-url", "https://x.org", "--out", str(out)])
    assert "<lastmod>2020-09-13</lastmod>" in (out / "sitemap.xml").read_text(encoding="utf-8")


def test_a_built_page_replaces_its_markdown_source(tmp_path: Path) -> None:
    """docs/guide.md built to site/guide.html is listed once, as the page."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "site").mkdir()
    (tmp_path / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
    (tmp_path / "docs" / "raw.md").write_text("# Raw\n", encoding="utf-8")
    (tmp_path / "site" / "guide.html").write_text("<title>Guide</title>", encoding="utf-8")
    out = tmp_path / "out"
    si.main(["--root", str(tmp_path), "--base-url", "https://x.org", "--out", str(out)])
    sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
    assert "https://x.org/site/guide.html" in sitemap
    assert "docs/guide.md" not in sitemap
    assert "https://x.org/docs/raw.md" in sitemap  # no build: the source is the page
    # llms-full.txt still reads the Markdown, which is what it is for.
    assert "Guide" in (out / "llms-full.txt").read_text(encoding="utf-8")
