"""
``--fix`` repairs what it can derive and keeps everything else as it was.

Defect classes from the audit of 2026-12-10, each found by running ``--fix``
on a small site: a Latin-1 page rewritten with replacement characters, a
hand-written robots.txt replaced wholesale, and a sitemap written with pages
the audit itself says must not be in it.
"""

from __future__ import annotations

from pathlib import Path

import audit_site as au
import findable

PAGE = (
    '<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>{title}</title>'
    "{extra}</head><body><h1>{title}</h1><p>Café crème.</p></body></html>"
)


def _page(path: Path, title: str = "Accueil", extra: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(PAGE.format(title=title, extra=extra), encoding="utf-8")


def _fix(root: Path) -> int:
    return au.main([str(root), "--base-url", "https://ex.com", "--fix", "--lang", "fr"])


def test_a_page_that_is_not_utf8_is_never_rewritten(tmp_path: Path) -> None:
    """Its bytes stay as they were, through audit --fix and findable --fix."""
    _page(tmp_path / "index.html")
    latin = PAGE.format(title="Crème", extra="").encode("latin-1")
    (tmp_path / "latin.html").write_bytes(latin)
    _fix(tmp_path)
    assert (tmp_path / "latin.html").read_bytes() == latin
    findable.fix_site(tmp_path, base_url="https://ex.com", lang="fr")
    assert (tmp_path / "latin.html").read_bytes() == latin


def test_a_written_robots_txt_keeps_its_rules(tmp_path: Path) -> None:
    """Only the missing Sitemap line is added; every Disallow stays."""
    _page(tmp_path / "index.html")
    (tmp_path / "robots.txt").write_text(
        "User-agent: *\nDisallow: /admin/\nDisallow: /private/\n", encoding="utf-8"
    )
    _fix(tmp_path)
    body = (tmp_path / "robots.txt").read_text(encoding="utf-8")
    assert "Disallow: /admin/" in body and "Disallow: /private/" in body
    assert "Sitemap: https://ex.com/sitemap.xml" in body
    _fix(tmp_path)
    assert (tmp_path / "robots.txt").read_text(encoding="utf-8").count("Sitemap:") == 1


def test_the_repaired_sitemap_is_the_one_the_audit_expects(tmp_path: Path) -> None:
    """No noindex page, no fragment; a blog beside index.html is walked."""
    _page(tmp_path / "index.html")
    _page(tmp_path / "blog" / "post.html", "Billet")
    _page(tmp_path / "thank-you.html", "Merci", '<meta name="robots" content="noindex">')
    (tmp_path / "head-partial.html").write_text('<link rel="icon" href="/x.svg">', "utf-8")
    _fix(tmp_path)
    sitemap = (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    assert "https://ex.com/blog/post.html" in sitemap
    assert "thank-you" not in sitemap
    assert "head-partial" not in sitemap
    rules = {f.rule for f in au.audit_indexes(tmp_path, "https://ex.com")}
    assert not rules & {"SITE103", "SITE104"}
