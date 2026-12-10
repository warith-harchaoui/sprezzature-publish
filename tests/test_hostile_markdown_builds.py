"""
A folder of Markdown as people really leave it still builds a correct site.

Each test is named after a defect class found on 2026-12-10 by feeding
``md_to_html`` a hostile corpus: a Latin-1 file, a symlink, a byte-order mark,
CRLF line ends, a shell comment in a code fence, Arabic, links between
sources, a ``.venv`` under ``docs/``. Before the fix, two of them stopped the
whole build with a traceback and the others shipped a wrong page in silence.
"""

from __future__ import annotations

import re
from pathlib import Path

import md_to_html
from _mdtext import html_head, markdown_summary, markdown_title


def _build(src: Path, out: Path) -> int:
    """Run the command line on ``src`` and return its exit code."""
    return md_to_html.main([str(src), "--out", str(out), "--lang", "en"])


def _head(page: Path) -> tuple[str, str, str]:
    return html_head(page.read_text(encoding="utf-8"))


def test_a_file_that_is_not_utf8_fails_alone(tmp_path: Path) -> None:
    """A Latin-1 file is reported and skipped; the pages after it still build."""
    src = tmp_path / "docs"
    src.mkdir()
    (src / "a.md").write_bytes("# Été\n\nÇa marche.\n".encode("latin-1"))
    (src / "b.md").write_text("# Good\n\nFine.\n", encoding="utf-8")
    out = tmp_path / "site"
    assert _build(src, out) == 1
    assert (out / "b.html").is_file()
    assert not (out / "a.html").exists()


def test_a_symlink_out_of_the_tree_still_builds(tmp_path: Path) -> None:
    """A source symlinked from elsewhere is a page of the tree it sits in."""
    elsewhere = tmp_path / "elsewhere.md"
    elsewhere.write_text("# Shared\n\nShared page.\n", encoding="utf-8")
    src = tmp_path / "docs"
    src.mkdir()
    (src / "shared.md").symlink_to(elsewhere)
    out = tmp_path / "site"
    assert _build(src, out) == 0
    assert (out / "shared.html").is_file()


def test_a_byte_order_mark_does_not_show_the_front_matter(tmp_path: Path) -> None:
    """Front matter behind a BOM and CRLF line ends is metadata, not prose."""
    src = tmp_path / "post.md"
    src.write_bytes(
        "﻿---\r\ntitle: From the front matter\r\ndescription: Said by the author.\r\n"
        "---\r\n# Heading\r\n\r\nBody.\r\n".encode()
    )
    out = tmp_path / "site"
    assert _build(src, out) == 0
    page = (out / "post.html").read_text(encoding="utf-8")
    assert "title: From" not in page
    title, _h1, description = _head(out / "post.html")
    assert title == "From the front matter"
    assert description == "Said by the author."


def test_a_broken_front_matter_does_not_stop_the_build(tmp_path: Path) -> None:
    """YAML that does not parse is dropped from the page, and the page builds."""
    src = tmp_path / "post.md"
    src.write_text("---\ntitle: [unclosed\n---\n# Real title\n\nBody.\n", encoding="utf-8")
    out = tmp_path / "site"
    assert _build(src, out) == 0
    title, _h1, _desc = _head(out / "post.html")
    assert title == "Real title"
    assert "unclosed" not in (out / "post.html").read_text(encoding="utf-8")


def test_a_heading_inside_code_is_not_the_title(tmp_path: Path) -> None:
    """A shell comment in a fence is neither the title nor the description."""
    src = tmp_path / "setup.md"
    src.write_text("```bash\n# install deps\npip install x\n```\n\nPlain prose.\n", "utf-8")
    out = tmp_path / "site"
    assert _build(src, out) == 0
    title, _h1, description = _head(out / "setup.html")
    assert title == "setup"
    assert description == "Plain prose."


def test_the_description_has_no_markdown(tmp_path: Path) -> None:
    """Emphasis marks and link syntax stay out of the meta description."""
    src = tmp_path / "p.md"
    src.write_text("# T\n\nL'équipe **gras** et [lien](autre.md), `code`.\n", "utf-8")
    out = tmp_path / "site"
    _build(src, out)
    _title, _h1, description = _head(out / "p.html")
    assert description == "L'équipe gras et lien, code."


def test_a_long_description_is_cut_at_a_word(tmp_path: Path) -> None:
    """Truncated at a word boundary and marked, never mid-word."""
    text = "# T\n\n" + " ".join(["anticonstitutionnellement"] * 20) + "\n"
    summary = markdown_summary(text)
    assert len(summary) <= 160
    assert summary.endswith("…")
    assert summary[:-1].split(" ")[-1] == "anticonstitutionnellement"


def test_a_right_to_left_page_says_so(tmp_path: Path) -> None:
    """An Arabic page carries ``dir="rtl"``, a French one ``dir="ltr"``."""
    src = tmp_path / "ar.md"
    src.write_text("# مرحبا\n\nهذا نص عربي.\n", "utf-8")
    out = tmp_path / "site"
    md_to_html.main([str(src), "--out", str(out), "--lang", "ar"])
    assert re.search(r'<html lang="ar" dir="rtl"', (out / "ar.html").read_text("utf-8"))
    assert md_to_html.text_direction("fr") == "ltr"
    assert md_to_html.text_direction("fa-IR") == "rtl"


def test_links_to_markdown_sources_point_at_pages(tmp_path: Path) -> None:
    """``guide.md#x`` becomes ``guide.html#x``; absolute URLs are untouched."""
    src = tmp_path / "index.md"
    src.write_text(
        "# T\n\n[a](guide.md#install) [b](https://x.org/raw.md) [c](#top) "
        "[d](../notes.markdown?v=1) [e](mailto:a@b.org)\n",
        "utf-8",
    )
    out = tmp_path / "site"
    _build(src, out)
    hrefs = re.findall(r'<a href="([^"]*)"', (out / "index.html").read_text("utf-8"))
    assert "guide.html#install" in hrefs
    assert "https://x.org/raw.md" in hrefs
    assert "../notes.html?v=1" in hrefs
    assert "mailto:a@b.org" in hrefs
    assert not any(h.endswith(".md") and "://" not in h for h in hrefs)


def test_hidden_and_vendored_folders_are_not_pages(tmp_path: Path) -> None:
    """A ``.venv`` or ``node_modules`` under the source tree is not walked."""
    src = tmp_path / "docs"
    (src / ".venv" / "lib").mkdir(parents=True)
    (src / "node_modules" / "pkg").mkdir(parents=True)
    (src / ".venv" / "lib" / "README.md").write_text("# Vendored\n", "utf-8")
    (src / "node_modules" / "pkg" / "README.md").write_text("# Vendored\n", "utf-8")
    (src / "page.md").write_text("# Page\n", "utf-8")
    assert [p.name for p in md_to_html.gather_inputs(src)] == ["page.md"]


def test_odd_filenames_build_where_expected(tmp_path: Path) -> None:
    """Spaces and accents in folder and file names are kept in the output tree."""
    src = tmp_path / "docs"
    (src / "sous dossier").mkdir(parents=True)
    (src / "sous dossier" / "été 2026.md").write_text("# Été\n\nTexte.\n", "utf-8")
    out = tmp_path / "site"
    assert _build(src, out) == 0
    assert (out / "sous dossier" / "été 2026.html").is_file()


def test_an_empty_file_builds_a_page_named_after_it(tmp_path: Path) -> None:
    src = tmp_path / "empty.md"
    src.write_text("", "utf-8")
    out = tmp_path / "site"
    assert _build(src, out) == 0
    title, _h1, description = _head(out / "empty.html")
    assert (title, description) == ("empty", "")


def test_the_theme_switch_names_what_it_shows(tmp_path: Path) -> None:
    """Its accessible name contains its visible label (WCAG 2.5.3, label in name)."""
    src = tmp_path / "p.md"
    src.write_text("# T\n", "utf-8")
    out = tmp_path / "site"
    _build(src, out)
    page = (out / "p.html").read_text("utf-8")
    label = re.search(r'aria-label="([^"]*)">\s*<span id="theme-toggle-label">(\w+)<', page)
    assert label is not None
    assert label.group(2) in label.group(1)
    # Storage that throws (private window) must not kill the switch.
    assert "try { s=localStorage.getItem(KEY); }" in page


def test_setext_and_closing_hashes_are_titles() -> None:
    assert markdown_title("Title\n=====\n\nBody\n") == "Title"
    assert markdown_title("# Closed #\n") == "Closed"
    assert markdown_title("    # indented code\n") == ""


def test_a_dark_mode_reader_sees_no_white_flash(tmp_path: Path) -> None:
    """The scheme is set by a blocking script in the head, before the first paint."""
    src = tmp_path / "p.md"
    src.write_text("# T\n", "utf-8")
    out = tmp_path / "site"
    _build(src, out)
    page = (out / "p.html").read_text("utf-8")
    head = page[: page.index("</head>")]
    assert '<meta name="color-scheme" content="light dark">' in head
    assert "prefers-color-scheme: dark" in head.split("tailwindcss")[0]
