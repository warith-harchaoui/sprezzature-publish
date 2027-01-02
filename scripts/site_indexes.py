#!/usr/bin/env python3
"""
site_indexes
============

Generate the standard set of site-index files for a project's web output.

Always emitted
--------------

* **``robots.txt``** — controls crawler access; references the sitemap.
* **``sitemap.xml``** — per the sitemaps.org spec (XML 0.9 namespace).
* **``llms.txt``** — per https://llmstxt.org/. Title, summary, and a
  bullet list of important pages.
* **``llms-full.txt``** — the companion "full-text" variant: the
  complete Markdown of every page concatenated into a single file so
  an agent can ingest the whole site in one request instead of
  crawling ``llms.txt``'s links page by page. Only **Markdown**
  sources are concatenated (never generated HTML), which keeps the
  file free of raw tags / image attributes and avoids duplicating
  pages that exist as both ``.md`` and rendered ``.html``. Opt out
  with ``--no-llms-full``.

Conditional
-----------

* **``feed.atom``** — Atom 1.0 (RFC 4287). Emitted when a blog directory
  (``posts/``, ``blog/`` or ``articles/``) is detected at the project root, or when
  ``--feed-from DIR`` is supplied. RSS 2.0 is available with ``--rss``
  for clients that haven't moved past 2002. Sites without a blog but
  with CHANGELOG.md-driven release notes (e.g. sprezzature.ai) build a
  feed with ``changelog_feed.py`` instead, which imports
  :func:`render_atom` / :func:`render_rss` from this module rather than
  duplicating the XML-rendering logic.
* **``humans.txt``** — per https://humanstxt.org/. Emitted only when
  ``--humans`` is passed or an ``AUTHORS`` / ``CREDITS`` file exists at
  the project root.

Specs honored
-------------
* robots.txt — Google Search Central:
  https://developers.google.com/search/docs/crawling-indexing/robots/robots_txt
* Sitemap — https://www.sitemaps.org/protocol.html
* llms.txt — https://llmstxt.org/
* Atom 1.0 — RFC 4287 (https://datatracker.ietf.org/doc/html/rfc4287)
* RSS 2.0 — https://www.rssboard.org/rss-specification
* humans.txt — https://humanstxt.org/Standard.html

Usage
-----
::

    # Most common: emit the three always-on files
    python site_indexes.py --root . --base-url https://example.com

    # Project with a blog
    python site_indexes.py --root . --base-url https://example.com --feed-from posts

    # Force RSS 2.0 instead of Atom
    python site_indexes.py --root . --base-url https://example.com --feed-from posts --rss

    # Ship a humans.txt (will read AUTHORS / CREDITS if present)
    python site_indexes.py --root . --base-url https://example.com --humans

    # Choose a non-default output directory
    python site_indexes.py --root . --base-url https://example.com --out public

Notes
-----
* Python 3.10+, click and the standard library only.
* The script reads ``.html`` files at the project root and inside common
  output folders (``public/``, ``dist/``, ``site/``, ``_site/``,
  ``build/``) to populate sitemap and llms.txt. ``.md`` files at the
  root and under ``docs/`` are also included.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import datetime
import re
import sys
from pathlib import Path as _PathHelper

sys.path.insert(0, str(_PathHelper(__file__).resolve().parent))
import json
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from dataclasses import dataclass
from email.utils import format_datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote, urljoin

import click  # noqa: E402
from _click import run_command, sprezzature_command  # noqa: E402
from _mdtext import html_head, markdown_summary, markdown_title, read_source  # noqa: E402

from sprezzature_publish._contract import guard  # noqa: E402

# ── Module-level configuration ────────────────────────────────────────────────

#: Directories at the project root that may contain static HTML output.
WEB_OUTPUT_DIRS: tuple[str, ...] = ("public", "dist", "site", "_site", "build", "out")


# ── Audio enclosure plumbing ──────────────────────────────────────────────


@dataclass(frozen=True)
class AudioEntry:
    """
    One ``<enclosure>`` row's worth of information about a narration.

    Attributes
    ----------
    path : str
        Relative path of the audio file (from site root), e.g.
        ``audio/2026-06-21-hello.wav``.
    mime_type : str
        Media type, e.g. ``audio/wav`` or ``audio/mpeg``. RSS
        readers use this to pick a player.
    length_bytes : int
        File size in bytes. The RSS 2.0 spec requires ``length`` on
        every enclosure; we fall back to 0 when the file isn't
        reachable.
    """

    path: str
    mime_type: str
    length_bytes: int


#: Map audio file extensions to RFC 2046 media types. Narration
#: typically lands as WAV (lossless, what the engines produce) or
#: MP3 (after the user re-encodes for distribution).
_AUDIO_MIME: dict[str, str] = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
}


def load_audio_manifest(
    manifest_path: Path,
    audio_root: Path | None = None,
) -> dict[str, AudioEntry]:
    """
    Read ``out/audio/manifest.json`` and return a feed-ready mapping.

    The narration manifest is keyed by the **source Markdown path**;
    the feed renderers look up by **post HTML stem** (the relative
    URL without ``.html``). This helper normalises the key by
    stripping the source extension so the renderer's lookup works
    on both ``posts/foo.md → posts/foo``.

    Parameters
    ----------
    manifest_path : Path
        Path to the JSON manifest written by ``narrate_post.py``.
        Missing / unreadable files yield an empty mapping; this is
        a soft feature and should never crash feed generation.
    audio_root : Path or None, optional
        Directory the audio paths in the manifest are relative to.
        When set, the renderer stats each audio file to populate
        ``length_bytes``; when None, lengths default to 0.

    Returns
    -------
    dict
        ``{post_stem: AudioEntry}`` ready to pass to
        :func:`render_rss` / :func:`render_atom`.
    """
    if not manifest_path.is_file():
        return {}
    try:
        rows = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(rows, list):
        return {}

    out: dict[str, AudioEntry] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        source: str = str(row.get("source", "")).strip()
        audio: str = str(row.get("audio", "")).strip()
        if not source or not audio:
            continue
        # Strip the source extension to get the stem used by feeds.
        stem: str = Path(source).with_suffix("").as_posix()
        # Detect media type from extension; fall back to a generic
        # value rather than skipping the row.
        ext: str = Path(audio).suffix.lower()
        mime: str = _AUDIO_MIME.get(ext, "application/octet-stream")
        # File size is only known when we can resolve the audio path.
        length_bytes: int = 0
        if audio_root is not None:
            candidate: Path = (audio_root / audio).resolve()
            if candidate.is_file():
                length_bytes = candidate.stat().st_size
        out[stem] = AudioEntry(
            path=audio,
            mime_type=mime,
            length_bytes=length_bytes,
        )
    return out


#: Names recognized as a default blog folder when ``--feed-from`` is absent.
DEFAULT_BLOG_DIRS: tuple[str, ...] = ("posts", "blog", "articles")

#: Per-spec maximum number of URLs in a single sitemap. The sitemaps.org
#: protocol caps a single ``sitemap.xml`` at 50000 URLs / 50 MB; this
#: script does not split sitemaps because real-world projects emitting
#: more than 50000 pages need a dedicated tool.
SITEMAP_MAX_URLS: int = 50_000


# ── Utility helpers ────────────────────────────────────────────────────────


def _today_iso() -> str:
    """Return today's date as ISO-8601 (YYYY-MM-DD) in UTC."""
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def _format_url(base_url: str, rel_path: Path) -> str:
    """
    Combine the base URL with a relative project path.

    Parameters
    ----------
    base_url : str
        Origin of the published site, with or without a trailing slash.
    rel_path : Path
        Path relative to the project root (or the output directory).

    Returns
    -------
    str
        Fully-qualified URL. ``index.html`` is collapsed to a directory URL.
    """
    posix: str = rel_path.as_posix()
    # Strip ``index.html`` suffix so the URL looks like ``/section/`` rather
    # than ``/section/index.html`` — what most servers serve and what
    # crawlers prefer.
    if posix.endswith("/index.html"):
        posix = posix[: -len("index.html")]
    elif posix == "index.html":
        posix = ""
    if not base_url.endswith("/"):
        base_url = base_url + "/"
    # Percent-encoded, as RFC 3986 and the sitemap protocol require: a file
    # named "été 2026.md" gave a <loc> with a raw space, which is no URL, and
    # an llms.txt link Markdown cut at the space. ``%`` stays as it is, so a
    # path already encoded is not encoded twice; ``:`` is encoded, so
    # "a:b.html" is not read as a URL with the scheme "a".
    return urljoin(base_url, quote(posix, safe="/%!$&*+,;=~@"))


#: Suffixes read as HTML pages rather than Markdown sources.
HTML_SUFFIXES: frozenset[str] = frozenset({".html", ".htm", ".php"})


#: How much of a file is searched for a NUL: git's own test for a binary file.
_BINARY_HEAD: int = 8000


def refuse_binary(path: Path) -> None:
    """
    Raise ``ValueError`` when ``path`` holds no text a page is made of.

    A picture, or a page saved as UTF-16, decodes as UTF-8 to characters no
    tag is made of. The audits then judged an empty page, and a folder's only
    unreadable page left the sitemap without a word. Each holds a NUL byte near
    its start, which a UTF-8 page does not.
    """
    with path.open("rb") as handle:
        if b"\0" in handle.read(_BINARY_HEAD):
            raise ValueError(
                f"{path} is not UTF-8 text: it holds NUL bytes, as a binary file or a "
                "UTF-16 page does. Save it as UTF-8."
            )


def _read_text(path: Path) -> str:
    """
    A page's text for the indexes, never a reason to stop writing them.

    UTF-8 with its BOM and CRLF handled; a file in another encoding is read
    with the undecodable bytes dropped, as before.
    """
    try:
        return read_source(path)
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="ignore")


def _read_title(path: Path) -> str:
    """
    Extract a human-readable title from an HTML or Markdown page.

    Falls back to the file's stem when no title is found.

    Parameters
    ----------
    path : Path
        File to read.

    Returns
    -------
    str
        Title string.
    """
    text = _read_text(path)
    if path.suffix.lower() in HTML_SUFFIXES:
        title, h1, _desc = html_head(text)
        if title or h1:
            return title or h1
    else:
        found = markdown_title(text)
        if found:
            return found
    return path.stem.replace("-", " ").replace("_", " ").title()


def _read_description(path: Path) -> str:
    """
    Extract a one-sentence description from an HTML or Markdown page.

    Returns an empty string when no description is found. Used for
    llms.txt entries.
    """
    text = _read_text(path)
    if path.suffix.lower() in HTML_SUFFIXES:
        return html_head(text)[2]
    return markdown_summary(text)


#: Characters XML 1.0 forbids anywhere in a document. ElementTree writes them
#: as they come, so a stray U+0001 in a title made the whole feed unreadable
#: to every reader that parses it, which is all of them.
_XML_FORBIDDEN: re.Pattern[str] = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _xml(root: ET.Element) -> str:
    """
    Serialise ``root`` as a standalone XML document, well-formed whatever its text.

    The sitemap and the feed are built with bare tag names and an ``xmlns``
    attribute on the root, so the namespace is written as the default one.
    Qualified names came out as ``<ns0:urlset>`` in a sitemap, depending on
    whether an Atom feed had been rendered first in the same process, since
    ``ET.register_namespace`` is global.
    """
    body = ET.tostring(root, encoding="unicode", xml_declaration=False)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + _XML_FORBIDDEN.sub("", body) + "\n"


def _file_date(path: Path) -> str:
    """The day ``path`` last changed, ISO-8601, UTC; today when it cannot be read."""
    try:
        stamp = path.stat().st_mtime
    except OSError:
        return _today_iso()
    return datetime.datetime.fromtimestamp(stamp, tz=datetime.timezone.utc).date().isoformat()


# ── Page discovery ────────────────────────────────────────────────────────


def discover_pages(root: Path) -> list[Path]:
    """
    Discover web-facing pages in the project tree.

    Walks the project root looking for ``.html`` files at the root and in
    the conventional output directories (:data:`WEB_OUTPUT_DIRS`), plus
    ``.md`` **and** ``.html`` files under ``docs/`` and ``.md`` files at the
    root.

    The directory list is an allowlist on purpose: a stray ``.html`` under
    ``logs/`` or ``node_modules/`` is not a page, and a sitemap that says
    otherwise invites a crawler into somebody's build junk.

    Parameters
    ----------
    root : Path
        Project root.

    Returns
    -------
    list of Path
        Discovered files, in stable sorted order, paths relative to ``root``.
    """
    found: set[Path] = set()
    for pattern in ("*.html", "*.md"):
        for p in root.glob(pattern):
            if p.is_file():
                found.add(p.relative_to(root))
    for sub in WEB_OUTPUT_DIRS:
        d = root / sub
        if d.is_dir():
            for p in d.rglob("*.html"):
                found.add(p.relative_to(root))
    docs = root / "docs"
    if docs.is_dir():
        # Both suffixes: a project that writes its docs in Markdown and one
        # that was handed a folder of ready-made HTML are the same site to a
        # crawler. Scanning only ``.md`` here left the second kind out of
        # every sitemap it generated.
        for pattern in ("*.md", "*.html"):
            for p in docs.rglob(pattern):
                found.add(p.relative_to(root))
    return sorted(found)


def served_pages(pages: list[Path]) -> list[Path]:
    """
    The pages a visitor reaches: a Markdown source gives way to the page built from it.

    When ``docs/guide.md`` was rendered to ``site/guide.html`` (or to
    ``docs/guide.html`` beside it), the sitemap and ``llms.txt`` listed both,
    and the ``.md`` URL is a raw source the server may not even publish. The
    built page wins; a source with no build is kept, since then it is what
    the site serves.
    """
    built: set[str] = set()
    for rel in pages:
        if rel.suffix.lower() not in HTML_SUFFIXES:
            continue
        built.add(rel.with_suffix("").as_posix())
        if len(rel.parts) > 1 and rel.parts[0] in WEB_OUTPUT_DIRS:
            built.add(Path(*rel.parts[1:]).with_suffix("").as_posix())

    def _has_build(rel: Path) -> bool:
        keys = {rel.with_suffix("").as_posix()}
        if len(rel.parts) > 1 and rel.parts[0] == "docs":
            keys.add(Path(*rel.parts[1:]).with_suffix("").as_posix())
        return bool(keys & built)

    return [p for p in pages if p.suffix.lower() != ".md" or not _has_build(p)]


def announced_pages(root: Path) -> list[Path]:
    """
    The pages the sitemap and ``llms.txt`` name, relative to ``root``.

    The audit already answered this for ``--fix``, and this command kept an
    answer of its own: it announced ``head.html``, the snippet that
    ``sprezzature-publish-icons`` writes at the site root, and the pages that
    ask not to be indexed, and it missed a ``blog/`` beside ``index.html``.
    A file with neither document tag nor ``<title>`` is a snippet.
    """
    # Here and not at the top: audit_site imports this module.
    from audit_site import is_fragment, is_noindex, sitemap_pages

    def hidden(page: Path) -> bool:
        if page.suffix.lower() not in HTML_SUFFIXES:
            return False
        path = root / page
        refuse_binary(path)
        untitled = not re.search(r"<title\b", _read_text(path), re.I)
        return is_noindex(path) or (untitled and is_fragment(path))

    found = {*served_pages(discover_pages(root)), *sitemap_pages(root)}
    return sorted(page for page in found if not hidden(page))


# ── robots.txt ────────────────────────────────────────────────────────────


def render_robots(base_url: str, sitemap_url: str) -> str:
    """
    Render a minimal robots.txt allowing all crawlers.

    Parameters
    ----------
    base_url : str
        Site origin (for context only — not embedded).
    sitemap_url : str
        Absolute URL of the sitemap to advertise.

    Returns
    -------
    str
        File body.
    """
    # A conservative default: allow everything, point crawlers at the sitemap.
    return f"User-agent: *\nAllow: /\nSitemap: {sitemap_url}\n"


# ── sitemap.xml ───────────────────────────────────────────────────────────


def render_sitemap(base_url: str, pages: Iterable[tuple[Path, str]]) -> str:
    """
    Render a sitemap.xml document per sitemaps.org 0.9.

    Parameters
    ----------
    base_url : str
        Site origin.
    pages : iterable of (Path, str)
        ``(relative_path, lastmod_iso)`` tuples to include.

    Returns
    -------
    str
        XML document body.
    """
    SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
    urlset = ET.Element("urlset", {"xmlns": SITEMAP_NS})
    count: int = 0
    for rel, lastmod in pages:
        if count >= SITEMAP_MAX_URLS:
            break
        url = ET.SubElement(urlset, "url")
        ET.SubElement(url, "loc").text = _format_url(base_url, rel)
        if lastmod:
            ET.SubElement(url, "lastmod").text = lastmod
        count += 1
    return _xml(urlset)


# ── llms.txt ──────────────────────────────────────────────────────────────


def render_llms_txt(
    base_url: str,
    project_name: str,
    summary: str,
    sections: dict[str, list[tuple[str, str, str]]],
    *,
    offer: str = "",
    ctas: list[tuple[str, str]] | None = None,
) -> str:
    """
    Render an llms.txt file per https://llmstxt.org/.

    When the site declares what it offers and what a reader should do, the
    file **leads with it**: the offer as the summary, then a "Next step"
    section with each call to action's own URL (or install command), before
    any page. An agent acting for a reader can then hand over the link
    itself. Google says llms.txt neither helps nor harms its own ranking;
    the reader here is every other agent.

    Parameters
    ----------
    base_url : str
        Site origin, used to fully qualify the links.
    project_name : str
        H1 title.
    summary : str
        Single-paragraph blockquote summary.
    sections : dict
        Map from H2 heading to a list of ``(name, url, description)``
        link entries. ``description`` may be empty.
    offer : str, optional
        One sentence saying what is offered; used as the summary when
        ``summary`` is empty, and prepended to it otherwise.
    ctas : list of (str, str), optional
        ``(label, url)`` per call to action, primary first. A ``url`` with
        a space and no scheme is an install command and is printed as code.

    Returns
    -------
    str
        Markdown document body.
    """
    lines: list[str] = [f"# {project_name}", ""]
    quote = " ".join(x for x in (offer.strip(), summary.strip()) if x)
    if quote:
        lines.append(f"> {quote}")
        lines.append("")
    if ctas:
        lines.append("## Next step")
        lines.append("")
        for label, url in ctas:
            if " " in url and not re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I):
                lines.append(f"- {label}: `{url}`")
            else:
                full = (
                    url
                    if re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I)
                    else _format_url(base_url, Path(url.lstrip("/")))
                )
                lines.append(f"- [{label}]({full})")
        lines.append("")
    for heading, entries in sections.items():
        lines.append(f"## {heading}")
        lines.append("")
        for name, url, desc in entries:
            full = (
                url if url.startswith(("http://", "https://")) else _format_url(base_url, Path(url))
            )
            if desc:
                lines.append(f"- [{name}]({full}): {desc}")
            else:
                lines.append(f"- [{name}]({full})")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def carries_cta(path: Path, urls: list[str]) -> bool:
    """True when the page's source names one of the CTA destinations."""
    if not urls:
        return False
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return any(u and u in text for u in urls)


def parse_cta(value: str) -> tuple[str, str]:
    """``LABEL=URL`` → ``(label, url)``; the URL may itself contain ``=``."""
    label, sep, url = value.partition("=")
    if not sep or not label.strip() or not url.strip():
        raise ValueError(f"--cta expects LABEL=URL, got {value!r}")
    return label.strip(), url.strip()


# ── llms-full.txt ──────────────────────────────────────────────────────────

#: Soft size threshold (bytes) above which we nudge the user toward
#: curation even when no hard ``--llms-full-max-kb`` cap is set. Chosen
#: as a round ~200 KB — comfortably inside every current model context,
#: past which a "linked index + on-demand fetch" usually beats one blob.
LLMS_FULL_SOFT_LIMIT: int = 200 * 1024


def _strip_frontmatter(text: str) -> str:
    """
    Drop a leading YAML front-matter block from Markdown source.

    Front matter is page *metadata* (title, date, tags) — boilerplate
    for a full-text corpus, and we emit our own ``Source:`` line per
    page instead. A block is only stripped when the very first line is
    ``---`` and a closing ``---`` follows.

    Parameters
    ----------
    text : str
        Raw Markdown file contents.

    Returns
    -------
    str
        Body with any leading front-matter block removed.
    """
    if not text.startswith("---"):
        return text
    lines = text.splitlines()
    # First line must be exactly the fence (allow trailing whitespace).
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                return "\n".join(lines[i + 1 :]).lstrip("\n")
    return text


def render_llms_full_txt(
    base_url: str,
    project_name: str,
    summary: str,
    docs: list[tuple[str, str, str]],
    max_bytes: int = 0,
) -> tuple[str, list[str]]:
    """
    Render an ``llms-full.txt`` corpus — the full text of every page.

    The companion to :func:`render_llms_txt`: where ``llms.txt`` links
    to pages, this concatenates their **Markdown** bodies into one file
    an agent can ingest in a single request. Only Markdown is passed in
    (see :func:`main`), so the output carries no HTML tags, image
    attributes, nav, or footer boilerplate, and never duplicates a page
    that ships as both ``.md`` and rendered ``.html``.

    Parameters
    ----------
    base_url : str
        Site origin, used to fully qualify each ``Source:`` URL.
    project_name : str
        H1 title.
    summary : str
        Single-paragraph blockquote summary (may be empty).
    docs : list of (str, str, str)
        ``(title, url, body)`` per page, already in priority order
        (most important first) so any budget truncation keeps the
        pages that matter.
    max_bytes : int, optional
        Hard size budget. When > 0, pages are appended in order until
        the next page would exceed the budget; the rest are dropped and
        returned as ``dropped`` rather than silently truncated. ``0``
        (default) means no cap.

    Returns
    -------
    (str, list of str)
        The document body, and the list of page titles that were
        dropped to honor ``max_bytes`` (empty when nothing was cut).
    """
    header: list[str] = [f"# {project_name}", ""]
    if summary:
        header.append(f"> {summary}")
        header.append("")
    header.append(
        "> Full text of the pages linked from llms.txt, concatenated for "
        "single-request ingestion by AI agents. Markdown sources only."
    )
    header.append("")
    head_text: str = "\n".join(header)

    # ── Assemble page blocks, respecting the optional byte budget. ──
    budget: int = max_bytes if max_bytes > 0 else 0
    running: int = len(head_text.encode("utf-8"))
    blocks: list[str] = []
    dropped: list[str] = []
    for title, url, body in docs:
        full = url if url.startswith(("http://", "https://")) else _format_url(base_url, Path(url))
        block: str = f"## {title}\n\nSource: {full}\n\n{body.strip()}\n"
        block_bytes: int = len(("\n---\n\n" + block).encode("utf-8"))
        if budget and running + block_bytes > budget and blocks:
            # Budget reached — drop this and every remaining page.
            dropped.append(title)
            continue
        blocks.append(block)
        running += block_bytes

    body_text: str = head_text + "\n---\n\n" + "\n---\n\n".join(blocks)
    return body_text.rstrip() + "\n", dropped


# ── Atom feed ─────────────────────────────────────────────────────────────


def render_atom(
    base_url: str,
    feed_id: str,
    feed_title: str,
    posts: list[tuple[Path, str, str, str]],
    audio_entries: dict[str, AudioEntry] | None = None,
    entry_ids: dict[str, str] | None = None,
    entry_links: dict[str, str] | None = None,
    author: str = "",
) -> str:
    """
    Render an Atom 1.0 feed per RFC 4287.

    Parameters
    ----------
    base_url : str
        Site origin.
    feed_id : str
        Permanent feed URI (e.g. ``tag:example.com,2026:feed``).
    feed_title : str
        Human-readable feed title.
    posts : list of (Path, str, str, str)
        ``(relative_path, title, updated_iso, summary)`` per post, in
        reverse-chronological order. ``relative_path`` doubles as the
        lookup key (via ``.as_posix()``) for ``entry_ids`` and
        ``entry_links`` below; it need not resolve to a real file when
        those are supplied.
    audio_entries : dict or None, optional
        Mapping of *post stem* (the relative HTML path without
        ``.html``) → :class:`AudioEntry`. When present, each matching
        post gets a ``<link rel="enclosure">`` so podcast apps see
        the narration as an audio item.
    entry_ids : dict or None, optional
        Mapping of ``relative_path.as_posix()`` → a stable ``<id>``
        override (e.g. a ``tag:`` URI). Lets callers whose posts are
        not on-site pages (e.g. an aggregated CHANGELOG feed) supply
        their own permanent identifiers instead of the derived URL.
    entry_links : dict or None, optional
        Mapping of ``relative_path.as_posix()`` → an absolute URL
        override for the entry's ``<link>`` (and, unless ``entry_ids``
        overrides it too, its ``<id>``). Lets entries point off-site
        (e.g. a package's CHANGELOG.md on GitHub) rather than at a
        page under ``base_url``.
    author : str, optional
        The feed's ``<author><name>``. RFC 4287 requires an author on the
        feed or on every entry; without one the W3C validator rejects the
        feed. Defaults to ``feed_title``.

    Returns
    -------
    str
        Atom XML document body.
    """
    ATOM_NS = "http://www.w3.org/2005/Atom"
    feed = ET.Element("feed", {"xmlns": ATOM_NS})
    ET.SubElement(feed, "title").text = feed_title
    ET.SubElement(feed, "id").text = feed_id
    feed_author = ET.SubElement(feed, "author")
    ET.SubElement(feed_author, "name").text = author or feed_title

    link_self = ET.SubElement(feed, "link")
    link_self.set("rel", "self")
    link_self.set("href", _format_url(base_url, Path("feed.atom")))
    link_html = ET.SubElement(feed, "link")
    link_html.set("rel", "alternate")
    link_html.set("type", "text/html")
    link_html.set("href", base_url)

    # The feed-level ``<updated>`` mirrors the newest entry.
    feed_updated: str = posts[0][2] if posts else _today_iso() + "T00:00:00Z"
    ET.SubElement(feed, "updated").text = feed_updated

    for rel, title, updated, summary in posts:
        entry = ET.SubElement(feed, "entry")
        ET.SubElement(entry, "title").text = title
        key: str = rel.as_posix()
        post_url: str = (entry_links or {}).get(key) or _format_url(base_url, rel)
        ET.SubElement(entry, "id").text = (entry_ids or {}).get(key) or post_url
        link = ET.SubElement(entry, "link")
        link.set("rel", "alternate")
        link.set("type", "text/html")
        link.set("href", post_url)
        ET.SubElement(entry, "updated").text = updated
        if summary:
            ET.SubElement(entry, "summary").text = summary
        # Optional audio enclosure for podcast-app consumption.
        audio = (audio_entries or {}).get(rel.with_suffix("").as_posix())
        if audio is not None:
            audio_link = ET.SubElement(entry, "link")
            audio_link.set("rel", "enclosure")
            audio_link.set("type", audio.mime_type)
            audio_link.set("href", _format_url(base_url, Path(audio.path)))
            if audio.length_bytes > 0:
                audio_link.set("length", str(audio.length_bytes))

    return _xml(feed)


# ── RSS 2.0 feed (alternative output) ─────────────────────────────────────


def render_rss(
    base_url: str,
    feed_title: str,
    feed_description: str,
    posts: list[tuple[Path, str, str, str]],
    audio_entries: dict[str, AudioEntry] | None = None,
    entry_ids: dict[str, str] | None = None,
    entry_links: dict[str, str] | None = None,
) -> str:
    """
    Render an RSS 2.0 feed.

    Parameters
    ----------
    base_url : str
        Site origin.
    feed_title : str
        Channel title.
    feed_description : str
        Channel description.
    posts : list of (Path, str, str, str)
        ``(relative_path, title, updated_iso, summary)`` per post.
        ``relative_path`` doubles as the lookup key (via
        ``.as_posix()``) for ``entry_ids`` and ``entry_links`` below;
        it need not resolve to a real file when those are supplied.
    audio_entries : dict or None, optional
        Mapping of *post stem* (the relative HTML path without
        ``.html``) → :class:`AudioEntry`. When present, each matching
        post gets an ``<enclosure>`` row — the feed becomes a valid
        podcast feed automatically consumable in any podcast app.
    entry_ids : dict or None, optional
        Mapping of ``relative_path.as_posix()`` → a stable ``<guid>``
        override. Lets callers whose posts are not on-site pages
        (e.g. an aggregated CHANGELOG feed) supply their own
        permanent identifiers instead of the derived URL.
    entry_links : dict or None, optional
        Mapping of ``relative_path.as_posix()`` → an absolute URL
        override for the item's ``<link>`` (and, unless ``entry_ids``
        overrides it too, its ``<guid>``). Lets entries point off-site
        (e.g. a package's CHANGELOG.md on GitHub) rather than at a
        page under ``base_url``.

    Returns
    -------
    str
        RSS XML document body.
    """
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = feed_title
    ET.SubElement(channel, "link").text = base_url
    ET.SubElement(channel, "description").text = feed_description
    if posts:
        # ``email.utils.format_datetime`` produces RFC 822 dates, which RSS
        # requires (not ISO-8601 like Atom).
        try:
            dt = datetime.datetime.fromisoformat(posts[0][2].replace("Z", "+00:00"))
            ET.SubElement(channel, "lastBuildDate").text = format_datetime(dt)
        except ValueError:
            pass

    for rel, title, updated, summary in posts:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = title
        key: str = rel.as_posix()
        link_url: str = (entry_links or {}).get(key) or _format_url(base_url, rel)
        ET.SubElement(item, "link").text = link_url
        ET.SubElement(item, "guid").text = (entry_ids or {}).get(key) or link_url
        if summary:
            ET.SubElement(item, "description").text = summary
        try:
            dt = datetime.datetime.fromisoformat(updated.replace("Z", "+00:00"))
            ET.SubElement(item, "pubDate").text = format_datetime(dt)
        except ValueError:
            pass
        # Optional audio enclosure for podcast-app consumption. The
        # ``length`` attribute is required by the RSS spec; we use 0
        # when the audio file isn't reachable so the feed still parses.
        audio = (audio_entries or {}).get(rel.with_suffix("").as_posix())
        if audio is not None:
            ET.SubElement(
                item,
                "enclosure",
                {
                    "url": _format_url(base_url, Path(audio.path)),
                    "length": str(audio.length_bytes),
                    "type": audio.mime_type,
                },
            )

    return _xml(rss)


# ── humans.txt ────────────────────────────────────────────────────────────


def render_humans(authors: list[str], site_meta: dict[str, str]) -> str:
    """
    Render a humans.txt file per humanstxt.org.

    Parameters
    ----------
    authors : list of str
        Author / contributor lines, e.g. ``"Warith HARCHAOUI - Author -
        warith@example.com - linkedin.com/in/warith-harchaoui"``.
    site_meta : dict
        Free-form key/value pairs for the ``/* SITE */`` section
        (``Last update``, ``Standards``, ``Components``, ``Software``).

    Returns
    -------
    str
        File body.
    """
    lines: list[str] = ["/* TEAM */", ""]
    if not authors:
        authors = ["Author -- see repository metadata."]
    lines.extend(authors)
    lines.append("")
    lines.append("/* SITE */")
    lines.append("")
    lines.append(f"Last update: {_today_iso()}")
    for key, value in site_meta.items():
        lines.append(f"{key}: {value}")
    lines.append("")
    return "\n".join(lines) + "\n"


def read_authors(root: Path) -> list[str]:
    """
    Read author lines from ``AUTHORS``, ``CREDITS``, or ``HUMANS`` files at
    the project root.

    Parameters
    ----------
    root : Path
        Project root.

    Returns
    -------
    list of str
        One non-empty line per author. Empty list when none of the files exist.
    """
    for name in ("AUTHORS", "AUTHORS.txt", "AUTHORS.md", "CREDITS", "CREDITS.txt", "HUMANS"):
        p = root / name
        if p.is_file():
            return [
                line.strip()
                for line in p.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.startswith("#")
            ]
    return []


# ── Blog-post discovery ────────────────────────────────────────────────────


def discover_posts(feed_dir: Path) -> list[tuple[Path, str, str, str]]:
    """
    Walk ``feed_dir`` and discover Markdown / HTML posts.

    Each post becomes a tuple ``(relative_path, title, updated_iso,
    summary)``. ``updated_iso`` is the file's mtime as an ISO-8601 UTC
    string.

    Parameters
    ----------
    feed_dir : Path
        Directory containing the blog posts.

    Returns
    -------
    list of tuple
        Posts in reverse-chronological order by mtime.
    """
    posts: list[tuple[Path, str, str, str]] = []
    for pattern in ("*.html", "*.md"):
        for p in feed_dir.rglob(pattern):
            if not p.is_file():
                continue
            # ``index.{html,md}`` at the feed root is the listing page; skip it.
            if p.name.lower() in {"index.html", "index.md"} and p.parent == feed_dir:
                continue
            # Built beside its source, a post was announced twice, once as raw
            # Markdown. The page wins, as it does in the sitemap.
            if p.suffix == ".md" and p.with_suffix(".html").is_file():
                continue
            stat = p.stat()
            updated = (
                datetime.datetime.fromtimestamp(stat.st_mtime, tz=datetime.timezone.utc)
                .isoformat(timespec="seconds")
                .replace("+00:00", "Z")
            )
            title = _read_title(p)
            summary = _read_description(p)
            posts.append((p, title, updated, summary))
    # Reverse chronological order — newest first.
    posts.sort(key=lambda x: x[2], reverse=True)
    # Convert paths to feed-relative for the renderer.
    rel_posts: list[tuple[Path, str, str, str]] = [
        (p[0].relative_to(feed_dir.parent), p[1], p[2], p[3]) for p in posts
    ]
    return rel_posts


# ── Orchestration ─────────────────────────────────────────────────────────


def find_blog_dir(root: Path, explicit: Path | None) -> Path | None:
    """
    Resolve the blog-posts directory.

    Parameters
    ----------
    root : Path
        Project root.
    explicit : Path or None
        Value of ``--feed-from`` (may be absolute or relative to ``root``).

    Returns
    -------
    Path or None
        Resolved directory, or ``None`` when no blog is detected.
    """
    if explicit is not None:
        candidate = explicit if explicit.is_absolute() else root / explicit
        return candidate if candidate.is_dir() else None
    for name in DEFAULT_BLOG_DIRS:
        candidate = root / name
        if candidate.is_dir():
            return candidate
    return None


@sprezzature_command(
    "sprezzature-publish-indexes",
    help="Generate robots.txt, sitemap.xml, llms.txt, an Atom or RSS "
    "feed and humans.txt for a static site. click and the standard library only.",
    epilog="\b\n"
    "Examples:\n"
    "  sprezzature-publish-indexes --root . --base-url https://example.com\n"
    "  sprezzature-publish-indexes --root . --base-url https://example.com --feed-from posts\n"
    "  sprezzature-publish-indexes --root . --base-url https://example.com --rss --humans\n",
)
@click.option(
    "--root",
    type=click.Path(path_type=Path),
    default=Path("."),
    help="Project root. Default: current directory.",
)
@click.option(
    "--base-url",
    "base_url",
    required=True,
    help="Absolute origin of the published site (e.g. https://example.com).",
)
@click.option(
    "--out",
    type=click.Path(path_type=Path),
    default=None,
    help="Output directory. Default: same as --root.",
)
@click.option(
    "--feed-from",
    "feed_from",
    type=click.Path(path_type=Path),
    default=None,
    help="Directory containing blog posts. When omitted, posts/, blog/ or articles/ is auto-detected.",
)
@click.option(
    "--rss",
    is_flag=True,
    help="Emit RSS 2.0 instead of Atom 1.0.",
)
@click.option(
    "--humans",
    is_flag=True,
    help="Emit humans.txt (always reads AUTHORS / CREDITS when present).",
)
@click.option(
    "--name",
    default="",
    help="Project name. Falls back to the H1 / <title> of the root README / index.",
)
@click.option(
    "--summary",
    default="",
    help="Site summary used in llms.txt blockquote.",
)
@click.option(
    "--offer",
    default="",
    help="One sentence saying what the site offers. llms.txt leads with it.",
)
@click.option(
    "--cta",
    multiple=True,
    metavar="LABEL=URL",
    help="A call to action, primary first; repeat for several. llms.txt lists "
    "them before any page, and the pages that carry them come first.",
)
@click.option(
    "--no-llms-full",
    "no_llms_full",
    is_flag=True,
    help="Skip llms-full.txt (the concatenated full-text corpus). "
    "By default it is emitted from the Markdown sources.",
)
@click.option(
    "--llms-full-max-kb",
    "llms_full_max_kb",
    type=int,
    default=0,
    help="Hard size budget (KB) for llms-full.txt. Pages are kept in "
    "priority order (README / index first) until the budget is "
    "reached; the rest are dropped and named in a warning. "
    "0 (default) means no cap.",
)
@click.option(
    "--audio-manifest",
    "audio_manifest",
    type=click.Path(path_type=Path),
    default=None,
    help="Path to out/audio/manifest.json (from narrate_post.py). "
    "When passed, feed entries gain <enclosure> rows so the "
    "blog feed doubles as a podcast feed.",
)
@click.option(
    "--audio-root",
    "audio_root",
    type=click.Path(path_type=Path),
    default=None,
    help="Directory the audio paths in --audio-manifest are relative "
    "to. When set, the renderer stats each file to populate the "
    "enclosure 'length' attribute. Defaults to --root.",
)
def _cli(**options: Any) -> int:
    """Click command body: the flags arrive as keywords, the work is :func:`_run`."""
    options["cta"] = list(options["cta"])
    return _run(SimpleNamespace(**options))


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Writes the requested files into ``--out`` (default ``root``)."""
    return guard(lambda: run_command(_cli, argv), as_json=False)


def _note(*parts: object) -> None:
    """A progress line, on stderr: stdout carries a command's result alone (lot 7)."""
    print(*parts, file=sys.stderr)


def _run(args: SimpleNamespace) -> int:
    """Write the index files the parsed flags ask for; return the exit code."""
    try:
        ctas: list[tuple[str, str]] = [parse_cta(v) for v in args.cta]
    except ValueError as exc:
        # A usage error, exit 2, as a malformed flag value always was here.
        raise click.UsageError(str(exc)) from exc
    cta_urls: list[str] = [url for _, url in ctas]

    if not args.root.is_dir():
        # A mistyped root was created, then given an empty sitemap, with exit 0.
        raise click.UsageError(f"--root {args.root}: no such folder")
    root: Path = args.root.resolve()
    out_dir: Path = (args.out or root).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    base_url: str = args.base_url.rstrip("/")

    # Project metadata: prefer the README's title; fall back to the folder name.
    project_name: str = args.name
    if not project_name:
        # README.html is the landing page sprezzature-publish-html wrote.
        for candidate in ("README.md", "index.html", "index.md", "README.html"):
            path = root / candidate
            if path.is_file():
                project_name = _read_title(path)
                break
    if not project_name:
        project_name = root.name

    # 1. robots.txt
    sitemap_url: str = _format_url(base_url + "/", Path("sitemap.xml"))
    (out_dir / "robots.txt").write_text(
        render_robots(base_url, sitemap_url),
        encoding="utf-8",
    )
    _note(f"→ Wrote {out_dir / 'robots.txt'}")

    # 2. sitemap.xml
    # Every source, for llms-full.txt; the pages a visitor reaches, for the
    # sitemap and llms.txt.
    sources: list[Path] = discover_pages(root)
    pages: list[Path] = announced_pages(root)
    # The day each page last changed, not the day of the build: a lastmod
    # that moves on every run for every page tells a crawler nothing, and
    # Google says it ignores the field on a site where it is never accurate.
    sitemap_pages: list[tuple[Path, str]] = [(p, _file_date(root / p)) for p in pages]
    (out_dir / "sitemap.xml").write_text(
        render_sitemap(base_url, sitemap_pages),
        encoding="utf-8",
    )
    _note(f"→ Wrote {out_dir / 'sitemap.xml'} ({len(pages)} URL(s))")

    # 3. llms.txt
    sections: dict[str, list[tuple[str, str, str]]] = {"Pages": []}
    # Money pages first: the ones that carry a declared CTA.
    ordered = sorted(pages, key=lambda rel: not carries_cta(root / rel, cta_urls))
    for page in ordered:
        title = _read_title(root / page)
        desc = _read_description(root / page)
        sections["Pages"].append((title, page.as_posix(), desc))
    (out_dir / "llms.txt").write_text(
        render_llms_txt(
            base_url, project_name, args.summary, sections, offer=args.offer, ctas=ctas
        ),
        encoding="utf-8",
    )
    _note(f"→ Wrote {out_dir / 'llms.txt'}")

    # 3b. llms-full.txt — full-text corpus (Markdown sources only).
    if not args.no_llms_full:
        # Markdown only: rendered HTML is generated *from* these pages,
        # so including it would duplicate content and drag in tag / nav
        # boilerplate — the classic llms-full.txt bloat. Priority order
        # (README / index first, then the rest) so any budget truncation
        # keeps the pages that matter.
        def _priority(rel: Path) -> tuple[int, int, str]:
            money = 0 if carries_cta(root / rel, cta_urls) else 1
            name = rel.name.lower()
            if name in {"readme.md", "index.md"} and rel.parent == Path("."):
                return (money, 0, rel.as_posix())
            if rel.parent == Path("."):
                return (money, 1, rel.as_posix())
            return (money, 2, rel.as_posix())

        md_pages: list[Path] = sorted(
            (p for p in sources if p.suffix.lower() == ".md"), key=_priority
        )
        docs: list[tuple[str, str, str]] = []
        for page in md_pages:
            raw = (root / page).read_text(encoding="utf-8", errors="ignore")
            docs.append((_read_title(root / page), page.as_posix(), _strip_frontmatter(raw)))
        if docs:
            max_bytes: int = max(0, args.llms_full_max_kb) * 1024
            body, dropped = render_llms_full_txt(
                base_url,
                project_name,
                " ".join(x for x in (args.offer, args.summary) if x),
                docs,
                max_bytes=max_bytes,
            )
            (out_dir / "llms-full.txt").write_text(body, encoding="utf-8")
            size_kb: float = len(body.encode("utf-8")) / 1024
            kept: int = len(docs) - len(dropped)
            _note(f"→ Wrote {out_dir / 'llms-full.txt'} ({kept} page(s), {size_kb:.0f} KB)")
            if dropped:
                _note(
                    f"  ⚠ {len(dropped)} page(s) dropped to honor "
                    f"--llms-full-max-kb {args.llms_full_max_kb}: " + ", ".join(dropped)
                )
            elif not max_bytes and len(body.encode("utf-8")) > LLMS_FULL_SOFT_LIMIT:
                _note(
                    f"  ⚠ llms-full.txt is {size_kb:.0f} KB — large enough to "
                    "crowd a model's context. Consider --llms-full-max-kb, or "
                    "let llms.txt's linked index carry the long tail."
                )
        else:
            _note("→ No Markdown pages found; skipping llms-full.txt.")

    # 4. Feed (conditional)
    feed_dir: Path | None = find_blog_dir(root, args.feed_from)
    if feed_dir is not None:
        posts = discover_posts(feed_dir)
        if posts:
            # Optional audio manifest → podcast enclosures in the feed.
            audio_entries: dict[str, AudioEntry] = (
                load_audio_manifest(
                    args.audio_manifest,
                    audio_root=(args.audio_root or root),
                )
                if args.audio_manifest
                else {}
            )
            if args.rss:
                body = render_rss(
                    base_url,
                    feed_title=project_name,
                    feed_description=args.summary or f"{project_name} feed",
                    posts=posts,
                    audio_entries=audio_entries,
                )
                feed_path = out_dir / "rss.xml"
            else:
                # The feed's own URL: an Atom id must never change (RFC 4287,
                # 4.2.6), and the tag: URI used here carried the build date,
                # so every rebuild announced a new feed to every reader.
                feed_id = _format_url(base_url, Path("feed.atom"))
                body = render_atom(
                    base_url,
                    feed_id=feed_id,
                    feed_title=project_name,
                    posts=posts,
                    audio_entries=audio_entries,
                )
                feed_path = out_dir / "feed.atom"
            feed_path.write_text(body, encoding="utf-8")
            n_audio: int = sum(
                1 for p, _, _, _ in posts if p.with_suffix("").as_posix() in audio_entries
            )
            audio_note: str = f", {n_audio} with audio enclosure" if audio_entries else ""
            _note(f"→ Wrote {feed_path} ({len(posts)} post(s){audio_note})")
        else:
            _note(f"→ No posts found in {feed_dir}; skipping feed.")
    elif args.rss or args.feed_from is not None:
        _note("→ No folder of posts found; skipping feed. Name it with --feed-from.")

    # 5. humans.txt (opt-in or AUTHORS-driven)
    authors = read_authors(root)
    if args.humans or authors:
        site_meta: dict[str, str] = {
            "Language": "English",
            "Doctype": "HTML5",
            "Components": "vanilla JavaScript, Tailwind CSS, Roboto / Roboto Serif / Roboto Mono",
        }
        (out_dir / "humans.txt").write_text(
            render_humans(authors, site_meta),
            encoding="utf-8",
        )
        _note(f"→ Wrote {out_dir / 'humans.txt'}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
