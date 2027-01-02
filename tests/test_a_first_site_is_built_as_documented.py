"""
The README's sequence, run by somebody who has never run it.

Pages from Markdown, an icon set, the indexes, the calls to action, the FAQ,
the report: each step worked alone and lost something on the way to the next.
Every test below is one thing that was lost, on a five-page site written for
the purpose on 2027-01-02.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from pathlib import Path

import audit_site
import changelog_feed
import cta
import favicons
import lint_markdown
import md_to_html
import pytest
import site_indexes
from _content import read_site
from PIL import Image

PAGE = "<!doctype html><html lang='en'><head><title>{t}</title>{h}</head><body>{b}</body></html>"


def _indexes(root: Path, *more: str) -> int:
    return site_indexes.main(["--root", str(root), "--base-url", "https://kintsu.example", *more])


# ── pages ──────────────────────────────────────────────────────────────────


def test_the_page_names_the_images_it_needs_beside_it(tmp_path: Path) -> None:
    """The page is written to ``site/`` and its picture is not: nothing said so."""
    (tmp_path / "images").mkdir()
    Image.new("RGB", (40, 30)).save(tmp_path / "images" / "a bowl.png")
    source = tmp_path / "index.md"
    source.write_text(
        "# Bowl\n\n![A bowl](images/a%20bowl.png)\n\n![Far](https://x.org/b.png)\n",
        encoding="utf-8",
    )
    built = md_to_html.convert_one(source, tmp_path / "site")
    assert built.ok
    assert built.message == "ok (images to copy beside the page: images/a bowl.png)"
    # Built where the images already are, there is nothing to say.
    assert md_to_html.convert_one(source, tmp_path).message == "ok"


def test_a_2x_twin_with_a_space_in_its_name_keeps_one_url(tmp_path: Path) -> None:
    """In a ``srcset``, a space ends the URL: the 2x picture was never found."""
    Image.new("RGB", (40, 30)).save(tmp_path / "a bowl.png")
    Image.new("RGB", (80, 60)).save(tmp_path / "a bowl@2x.png")
    source = tmp_path / "index.md"
    source.write_text("# Bowl\n\n![A bowl](a%20bowl.png)\n", encoding="utf-8")
    page = md_to_html.convert_one(source, tmp_path).dst.read_text(encoding="utf-8")
    assert 'srcset="a%20bowl.png 1x, a%20bowl@2x.png 2x"' in page


# ── icons and indexes ──────────────────────────────────────────────────────


def test_an_svg_with_its_raster_is_not_asked_for_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    svg = tmp_path / "logo.svg"
    svg.write_text("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1 1'/>", encoding="utf-8")
    Image.new("RGBA", (64, 64)).save(tmp_path / "logo.png")
    out = str(tmp_path / "site")
    assert favicons.main([str(svg), "--raster", str(tmp_path / "logo.png"), "--out", out]) == 0
    assert "--raster" not in capsys.readouterr().err


def test_the_icon_snippet_and_a_hidden_page_are_not_announced(tmp_path: Path) -> None:
    """``icons`` then ``indexes``, in the README's order, listed ``head.html`` as a page.

    The audit already left out a fragment and a noindex page; the command that
    writes the sitemap had an answer of its own.
    """
    (tmp_path / "README.html").write_text(
        PAGE.format(t="Kintsu Workshop", h="", b="<h1>Hi</h1>"), encoding="utf-8"
    )
    (tmp_path / "thanks.html").write_text(
        PAGE.format(t="Thanks", h="<meta name='robots' content='noindex'>", b="Paid."),
        encoding="utf-8",
    )
    (tmp_path / "head.html").write_text('<link rel="icon" href="/favicon.ico">\n', encoding="utf-8")
    assert _indexes(tmp_path) == 0
    sitemap = (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    llms = (tmp_path / "llms.txt").read_text(encoding="utf-8")
    for text in (sitemap, llms):
        assert "README.html" in text
        assert "head.html" not in text
        assert "thanks.html" not in text
    # The name comes from the landing page the renderer wrote, not from the folder.
    assert llms.startswith("# Kintsu Workshop\n")


def test_a_mistyped_root_is_refused_and_not_created(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as stopped:
        _indexes(tmp_path / "siet")
    assert stopped.value.code == 2
    assert not (tmp_path / "siet").exists()


def test_a_feed_asked_for_and_not_written_is_said(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "index.html").write_text(PAGE.format(t="A", h="", b=""), encoding="utf-8")
    assert _indexes(tmp_path, "--rss") == 0
    assert "No folder of posts found" in capsys.readouterr().err


def test_a_post_built_beside_its_source_is_announced_once(tmp_path: Path) -> None:
    posts = tmp_path / "posts"
    posts.mkdir()
    (posts / "kiln.md").write_text("# First kiln\n\nIt came out whole.\n", encoding="utf-8")
    (posts / "draft.md").write_text("# Second kiln\n\nNot built yet.\n", encoding="utf-8")
    md_to_html.convert_one(posts / "kiln.md", posts)
    listed = sorted(post[0].as_posix() for post in site_indexes.discover_posts(posts))
    assert listed == ["posts/draft.md", "posts/kiln.html"]


def test_a_site_built_under_a_skipped_name_is_still_audited(tmp_path: Path) -> None:
    """``.private/site`` had every page skipped, by the name of a folder above it."""
    site = tmp_path / ".private" / "site"
    (site / "node_modules").mkdir(parents=True)
    for page in (site / "index.html", site / "node_modules" / "demo.html"):
        page.write_text(PAGE.format(t="A", h="", b=""), encoding="utf-8")
    assert audit_site.gather_pages(site) == [site / "index.html"]


# ── calls to action and FAQ ────────────────────────────────────────────────


def _shop(tmp_path: Path) -> Path:
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text(
        PAGE.format(
            t="Kintsu",
            h="",
            b="<main><h1>Kintsu</h1><a href='https://cal.com/k/r'>Book a repair</a>"
            "<h2>How long does a repair take?</h2><p>Six weeks. Each layer of lacquer dries for a week.</p></main>",
        ),
        encoding="utf-8",
    )
    return site


def test_the_answers_given_in_the_terminal_are_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``cta site/`` asked which action the site is for, then forgot the answer."""
    site = _shop(tmp_path)
    monkeypatch.setattr(cta, "ask_plan", lambda candidates, top: cta.draft_plan(candidates))
    cta.main([str(site), "--ask"])
    assert cta.load_ctas(site / "ctas.yaml").ctas[0].url == "https://cal.com/k/r"


@pytest.mark.parametrize("tool", ["cta", "faq", "findable"])
def test_a_mistyped_plan_is_not_read_as_no_plan(tmp_path: Path, tool: str) -> None:
    import importlib

    main = importlib.import_module(tool).main
    more = ["--no-llm"] if tool == "faq" else []
    assert main([str(_shop(tmp_path)), "--ctas", str(tmp_path / "ctsa.yaml"), *more]) == 2


def test_a_broken_plan_is_not_counted_as_a_finding(tmp_path: Path) -> None:
    """1 says that the check found something; it never ran."""
    plan = tmp_path / "ctas.yaml"
    plan.write_text("- a list\n", encoding="utf-8")
    assert cta.main([str(_shop(tmp_path)), "--ctas", str(plan)]) == 2


def test_the_sites_own_short_answer_reaches_the_draft(tmp_path: Path) -> None:
    """The answer shares no word with its question, which vanished from the draft."""
    import faq

    build = faq.build_faq(read_site(_shop(tmp_path)))
    (item,) = [i for i in build.items if i.question == "How long does a repair take?"]
    assert item.answer == "Six weeks. Each layer of lacquer dries for a week."
    assert not item.next_step.startswith("[How long")


def test_an_audit_of_no_faq_does_not_call_it_consistent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import faq

    (tmp_path / "index.html").write_text(
        PAGE.format(t="Kintsu", h="", b="<p>Bowls repaired.</p>"), encoding="utf-8"
    )
    assert faq.main([str(tmp_path), "--audit"]) == 0
    assert capsys.readouterr().out.startswith("No FAQ on these pages")


# ── lint and changelog ─────────────────────────────────────────────────────


def test_fix_keeps_the_line_endings_of_the_file(tmp_path: Path) -> None:
    """``--fix`` strips trailing whitespace and nothing else: CRLF became LF."""
    page = tmp_path / "a.md"
    page.write_bytes(b"# A\r\n\r\nOne. \r\nTwo.\r\n")
    assert lint_markdown.main([str(page), "--fix"]) == 0
    assert page.read_bytes() == b"# A\r\n\r\nOne.\r\nTwo.\r\n"


def test_a_link_to_a_file_with_a_space_is_followed(tmp_path: Path) -> None:
    (tmp_path / "my guide.md").write_text("# G\n", encoding="utf-8")
    page = tmp_path / "a.md"
    page.write_text("# A\n\n[guide](my%20guide.md) and [gone](no%20guide.md)\n", encoding="utf-8")
    found = [f.message for f in lint_markdown.lint_file(page)[0] if f.rule == "MD050"]
    assert found == ["Local link target does not exist: no%20guide.md"]


def test_an_ai_pass_with_no_server_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def down(prompt: str, model: str) -> str:
        raise OSError("connection refused")

    monkeypatch.setattr(lint_markdown, "_ask", down)
    page = tmp_path / "a.md"
    page.write_text("# A\n\n$$\nx = 1\n$$\n", encoding="utf-8")
    assert lint_markdown.main([str(page), "--ai", "--ai-model", "m"]) == 0
    assert "--ai: no caption, OSError: connection refused" in capsys.readouterr().err


def test_a_mistyped_root_of_repositories_writes_no_feed(tmp_path: Path) -> None:
    """It wrote an empty feed over the real one, with exit 0."""
    out = tmp_path / "web"
    with pytest.raises(SystemExit) as stopped:
        changelog_feed.main(["--repos-root", str(tmp_path / "nowhere"), "--out", str(out)])
    assert stopped.value.code == 2
    assert not out.exists()


def test_a_repository_that_is_absent_is_not_called_undated(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    changelog_feed.main(["--repos-root", str(tmp_path), "--out", str(tmp_path / "web")])
    err = capsys.readouterr().err
    assert "sprezzature-ui/CHANGELOG.md: no such file" in err
    assert "no dated release headings found" not in err


# ── files that are not text ────────────────────────────────────────────────

#: A page in UTF-16 without its mark: valid UTF-8, with a NUL after each letter.
NOT_TEXT = {
    "utf-16": PAGE.format(t="Kintsu", h="", b="<h1>Hi</h1>").encode("utf-16-le"),
    "png": b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR",
}


@pytest.mark.parametrize("raw", NOT_TEXT.values(), ids=NOT_TEXT)
@pytest.mark.parametrize("tool", ["audit_site", "cta", "faq", "findable"])
@pytest.mark.parametrize("whole_site", [True, False], ids=["folder", "page"])
def test_a_page_that_is_not_text_is_not_judged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], tool: str, raw: bytes, whole_site: bool
) -> None:
    """An empty page was judged, or the page left the report of its folder unnamed."""
    import importlib

    (tmp_path / "about.html").write_text(PAGE.format(t="A", h="", b="Hi."), encoding="utf-8")
    page = tmp_path / "index.html"
    page.write_bytes(raw)
    more = {"faq": ["--audit"], "cta": ["--no-ask"]}.get(tool, [])
    target = str(tmp_path if whole_site else page)
    assert importlib.import_module(tool).main([target, *more]) == 2
    printed = capsys.readouterr()
    assert printed.out == ""
    assert "index.html is not UTF-8 text" in printed.err


def test_an_unreadable_page_does_not_leave_the_sitemap_in_silence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "about.html").write_bytes(NOT_TEXT["utf-16"])
    assert _indexes(tmp_path) == 1
    assert "about.html is not UTF-8 text" in capsys.readouterr().err


@pytest.mark.parametrize("raw", [b"# Caf\xe9\n", "# Coffee\n".encode("utf-16-le")])
def test_a_markdown_file_that_is_not_text_is_neither_clean_nor_rendered(
    tmp_path: Path, raw: bytes
) -> None:
    page = tmp_path / "a.md"
    page.write_bytes(raw)
    assert [f.rule for f in lint_markdown.lint_file(page)[0]] == ["MD000"]
    assert lint_markdown.main([str(page)]) == 2
    assert not md_to_html.convert_one(page, tmp_path / "site").ok
    # Beside a file that was read, the skipped one stays a warning.
    (tmp_path / "b.md").write_text("# B\n", encoding="utf-8")
    assert lint_markdown.main([str(tmp_path)]) == 0
