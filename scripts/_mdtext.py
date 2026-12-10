#!/usr/bin/env python3
"""
What a Markdown or HTML source says about itself: its title and its summary.

Written on 2026-12-10, when a hostile corpus showed three tools reading those
two facts with three different shortcuts, each wrong on a common file:

* a ``# install deps`` comment inside a fenced shell block became the title of
  a page that had no heading, and its first fence line, three backticks and
  ``bash``, became the meta description;
* a file saved with a byte-order mark kept its front matter on the page,
  because the front-matter pattern is anchored on the first character;
* a description kept its Markdown (``**gras**``, ``[lien](autre.md)``) and a
  crawler read the asterisks;
* an HTML ``content="L'équipe…"`` was cut at the apostrophe, and a
  ``<title>A &amp; B</title>`` was escaped a second time in the feed.

One reader now, used by ``md_to_html`` and ``site_indexes``.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

#: A YAML front-matter block, once newlines are normalised and the BOM is gone.
FRONTMATTER_RE: re.Pattern[str] = re.compile(
    r"\A---[ \t]*\n(?P<yaml>.*?)\n---[ \t]*(?:\n|\Z)", re.S
)

#: The opening line of a fenced code block: three backticks or three tildes.
_FENCE_RE: re.Pattern[str] = re.compile(r"^ {0,3}(`{3,}|~{3,})")

#: An ATX heading of level one, closing hashes allowed (``# Title #``).
_H1_RE: re.Pattern[str] = re.compile(r"^ {0,3}#[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")

#: Any ATX heading, any level, to skip when looking for prose.
_HEADING_RE: re.Pattern[str] = re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)")

#: A setext underline: ``===`` under a level-one heading, ``---`` under a two.
_SETEXT_RE: re.Pattern[str] = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")

#: How long a meta description gets: what a result page shows, roughly.
DESCRIPTION_MAX: int = 160


def read_source(path: Path) -> str:
    """
    Read a Markdown or HTML source as text, ready to parse.

    UTF-8 with or without a byte-order mark, and CRLF or CR line ends turned
    into LF, so every pattern anchored on ``\\A---\\n`` or ``^#`` sees the file
    the way its author does. A file that is not UTF-8 raises
    :class:`UnicodeDecodeError`: guessing an encoding would put mojibake on a
    public page, and the caller is the one who knows whether to skip the file
    or stop.
    """
    text = path.read_bytes().decode("utf-8-sig")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def load_yaml(text: str) -> Any:
    """
    ``yaml.safe_load`` without aliases.

    ``safe_load`` refuses to build objects, not to expand references: a
    355-byte page of nested ``*alias`` lists posted to ``/v1/cta`` held the
    server for eight seconds, and every added level multiplied that by ten.
    Content, front matter and ``ctas.yaml`` never need an alias, so one is a
    parse error here, like any other malformed YAML.
    """
    import yaml

    class _NoAliasLoader(yaml.SafeLoader):
        def compose_node(self, parent: Any, index: Any) -> Any:
            if self.check_event(yaml.AliasEvent):
                event = self.peek_event()
                raise yaml.composer.ComposerError(
                    None, None, "YAML aliases are not accepted", event.start_mark
                )
            return super().compose_node(parent, index)

    return yaml.load(text, Loader=_NoAliasLoader)  # noqa: S506 - a SafeLoader subclass


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """
    Split a Markdown text into its front matter and its body.

    A block that does not parse as a YAML mapping is still removed from the
    body (it is metadata, never prose for the reader) and yields an empty
    mapping: a typo in a ``date:`` line must not stop a whole site build.
    """
    text = text.lstrip("﻿")
    m = FRONTMATTER_RE.match(text)
    if not m:
        return {}, text
    body = text[m.end() :]
    try:
        meta = load_yaml(m.group("yaml"))
    except Exception:  # noqa: BLE001 - any YAML error means "no usable metadata"
        return {}, body
    return (meta if isinstance(meta, dict) else {}), body


def _prose_lines(body: str) -> list[tuple[str, str]]:
    """
    Tag each line of a Markdown body: ``code``, ``heading``, ``h1``, or ``text``.

    The fenced blocks are what the old shortcuts tripped on, so they are
    tracked properly here: a fence closes only on the same character, at
    least as long as the one that opened it.
    """
    tagged: list[tuple[str, str]] = []
    fence: str = ""
    lines = body.split("\n")
    for i, line in enumerate(lines):
        m = _FENCE_RE.match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = ""
            tagged.append(("code", line))
            continue
        if m:
            fence = m.group(1)
            tagged.append(("code", line))
            continue
        if _H1_RE.match(line):
            tagged.append(("h1", line))
        elif _HEADING_RE.match(line):
            tagged.append(("heading", line))
        elif (
            line.strip()
            and i + 1 < len(lines)
            and _SETEXT_RE.match(lines[i + 1])
            and not line.startswith(("    ", "\t"))
            and not (tagged and tagged[-1][0] == "text" and tagged[-1][1].strip())
        ):
            level = "h1-setext" if lines[i + 1].strip().startswith("=") else "heading-setext"
            tagged.append((level, line))
        else:
            tagged.append(("text", line))
    return tagged


def inline_to_text(markdown: str) -> str:
    """
    The words of one Markdown line or paragraph, without its markup.

    Links keep their text, images their alt, code its content; emphasis
    marks, HTML tags and entity escapes go. Whitespace is collapsed.
    """
    s = markdown
    s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", s)  # images → alt
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)  # inline links → text
    s = re.sub(r"\[([^\]]+)\]\[[^\]]*\]", r"\1", s)  # reference links → text
    s = re.sub(r"<[^>\n]+>", "", s)  # inline HTML and autolinks' brackets
    s = re.sub(r"`+([^`]*)`+", r"\1", s)  # code spans → content
    s = re.sub(r"(\*\*|__)(.+?)\1", r"\2", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", s)
    s = re.sub(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", r"\1", s)
    s = re.sub(r"~~(.+?)~~", r"\1", s)
    s = re.sub(r"\\([\\`*_{}\[\]()#+\-.!>])", r"\1", s)  # backslash escapes
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def markdown_title(text: str) -> str:
    """
    The first level-one heading of a Markdown text, as plain words.

    Front matter ``title:`` wins when present. Headings inside fenced code
    are not headings. Returns ``""`` when the document has none.
    """
    meta, body = split_frontmatter(text)
    if isinstance(meta.get("title"), str) and meta["title"].strip():
        return inline_to_text(meta["title"])
    for kind, line in _prose_lines(body):
        if kind == "h1":
            m = _H1_RE.match(line)
            if m:
                return inline_to_text(m.group(1))
        if kind == "h1-setext":
            return inline_to_text(line)
    return ""


def markdown_summary(text: str, limit: int = DESCRIPTION_MAX) -> str:
    """
    The first paragraph of prose of a Markdown text, as plain words.

    Front matter ``description:`` (or ``summary:``) wins when present.
    Skips headings, code, tables, HTML blocks, horizontal rules and lines
    that are only an image. A blockquote counts as prose: it is often the
    standfirst. Cut at a word boundary under ``limit`` characters, with an
    ellipsis when cut; ``limit=0`` keeps the paragraph whole.
    """
    meta, body = split_frontmatter(text)
    for key in ("description", "summary"):
        if isinstance(meta.get(key), str) and meta[key].strip():
            return _cut(inline_to_text(meta[key]), limit)
    paragraph: list[str] = []
    tagged = _prose_lines(body)
    skip_next = False
    for kind, line in tagged:
        if skip_next:  # the underline of a setext heading
            skip_next = False
            continue
        stripped = line.strip()
        if kind in ("h1-setext", "heading-setext"):
            skip_next = True
            if paragraph:
                break
            continue
        is_prose = (
            kind == "text"
            and stripped
            and not stripped.startswith(("<", "|", "[//]:"))
            and not re.fullmatch(r"([-*_])(\s*\1){2,}", stripped)
            and not re.fullmatch(r"!\[[^\]]*\]\([^)]*\)", stripped)
            and not re.match(r"^\[[^\]]+\]:\s", stripped)
        )
        if is_prose:
            paragraph.append(stripped.lstrip(">").strip())
        elif paragraph:
            break
    return _cut(inline_to_text(" ".join(paragraph)), limit)


def _cut(text: str, limit: int) -> str:
    """Shorten ``text`` to ``limit`` characters at a word boundary, marking the cut."""
    if not limit or len(text) <= limit:
        return text
    head = text[: limit - 1]
    if " " in head:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip(" ,;:.-") + "…"


class _HeadReader(HTMLParser):
    """Collect ``<title>``, the first ``<h1>`` and ``<meta name=description>``."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title: str = ""
        self.h1: str = ""
        self.description: str = ""
        self._in: str = ""
        self._buf: list[str] = []
        self._seen: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "meta":
            a = {k.lower(): (v or "") for k, v in attrs}
            if a.get("name", "").lower() == "description" and not self.description:
                self.description = a.get("content", "").strip()
        elif tag in ("title", "h1") and tag not in self._seen and not self._in:
            self._in, self._buf = tag, []

    def handle_endtag(self, tag: str) -> None:
        if tag == self._in:
            text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            setattr(self, tag, text)
            self._seen.add(tag)
            self._in = ""

    def handle_data(self, data: str) -> None:
        if self._in:
            self._buf.append(data)


def html_head(text: str) -> tuple[str, str, str]:
    """
    ``(title, first h1, meta description)`` of an HTML or PHP page, unescaped.

    A parser rather than a pattern: attribute order, quote style, an
    apostrophe inside a double-quoted ``content``, uppercase tags and
    character references all come out the way a browser reads them.
    """
    reader = _HeadReader()
    try:
        reader.feed(text)
        reader.close()
    except Exception:  # noqa: BLE001 - a page too broken to parse has no title
        pass
    return reader.title, reader.h1, reader.description
