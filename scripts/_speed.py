#!/usr/bin/env python3
"""
_speed
======

The first-paint rules of ``audit_site``: what a page asks the network for
before a phone can draw it.

Each rule is a measurement before it is a rule. On deraison.ai, on
2026-12-30, a slow 4G phone (1.6 Mbit/s, 150 ms RTT, cold cache) showed:

* the Tailwind Play CDN plus Google Fonts held first paint at 6.9 to 7.3 s;
  a compiled sheet and self-hosted WOFF2 brought the LCP (Largest
  Contentful Paint, when the biggest element of the first screen is drawn)
  to about 0.45 s;
* images in a closed menu and below the fold were fetched at once and
  competed with the hero; ``loading="lazy"`` took a page from 4.9 s to 1.9 s;
* ``@font-face`` without ``font-display`` hides the text for up to 3 s,
  ``block`` being the default.

The rules, all read from the HTML source with no browser:

``SITE020`` (warning) the Tailwind Play CDN script, which compiles the CSS
in the browser on every visit. Tailwind documents it as a development tool.
``SITE021`` (warning) a stylesheet from ``fonts.googleapis.com``, linked or
``@import``-ed: one more origin to reach before text shows. The remedy is
self-hosting; a font preload was measured and rejected (first paint 200 to
700 ms later), so no message suggests one.
``SITE022`` (warning) an ``@font-face`` without ``font-display``, in an
inline ``<style>`` or, on disk, in a local stylesheet a page links (each
file reported once).
``SITE023`` (warning) the hero image, the first ``<img>`` outside the
header, the footer, the nav, a closed menu and ``<noscript>`` that is not
an icon, lacks
``fetchpriority="high"``, ``width`` or ``height``, or is ``loading="lazy"``.
``SITE024`` (warning) an ``<img>`` without ``loading="lazy"`` past the first
:data:`FIRST_SCREEN_IMAGES` in document order, or inside a closed menu
(``details`` or ``dialog`` without ``open``) wherever it sits. A heuristic:
the document order stands in for the fold, which only a browser knows. A
logo in a visible ``nav`` is on the first screen, so a ``nav`` alone is
not a closed menu.

What this module leaves to others: the size of an image against the size
it is drawn at, plus the reveal animations that wait for a script. Both
need a browser to judge.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple

#: The rule ids this module emits, in the order the audit reports them.
RULES: tuple[str, ...] = ("SITE020", "SITE021", "SITE022", "SITE023", "SITE024")

#: How many images document order allows before one must be lazy. Three is a
#: phone's first screen on the pages measured: a logo, a hero, one more.
FIRST_SCREEN_IMAGES = 3

#: Below this declared width, in CSS pixels, an image is an icon and never
#: the hero.
HERO_MIN_WIDTH = 100

#: Elements whose images stay hidden until somebody opens them, unless the
#: element carries ``open``.
MENU_TAGS: frozenset[str] = frozenset({"details", "dialog"})

#: Elements that frame a page rather than open it: their images are not the hero.
CHROME_TAGS: frozenset[str] = frozenset({"header", "footer", "nav"})

FONT_DISPLAY_MESSAGE = "@font-face without font-display: the text stays invisible up to 3 s."

PLAY_CDN_HOST = "cdn.tailwindcss.com"
GOOGLE_FONTS_HOST = "fonts.googleapis.com"

_FONT_FACE_RE = re.compile(r"@font-face\s*\{[^}]*\}", re.I)
_FONT_DISPLAY_RE = re.compile(r"font-display\s*:", re.I)
_GOOGLE_IMPORT_RE = re.compile(
    r"@import\s+(?:url\()?\s*['\"]?https?://fonts\.googleapis\.com", re.I
)


class SpeedFinding(NamedTuple):
    """One finding, which ``audit_site`` turns into its own ``Finding``.

    A tuple of its own so this module never imports ``audit_site`` back.
    Every rule here is a warning: a slow page is still a findable one.
    """

    path: str
    line: int
    rule: str
    message: str
    remedy: str


@dataclass
class Image:
    """One ``<img>`` and where it sits."""

    line: int
    attrs: dict[str, str]
    in_menu: bool
    in_chrome: bool


@dataclass
class SpeedFacts:
    """What the first-paint rules read from one page."""

    play_cdn: list[int] = field(default_factory=list)  # lines
    google_fonts: list[int] = field(default_factory=list)  # lines
    font_faces: list[int] = field(default_factory=list)  # lines lacking font-display
    stylesheets: list[str] = field(default_factory=list)  # linked hrefs
    images: list[Image] = field(default_factory=list)  # document order, <noscript> left out


class SpeedScanner(HTMLParser):
    """Collect :class:`SpeedFacts` in one pass over the document."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.facts = SpeedFacts()
        self._open: dict[str, int] = {}  # tag -> depth, for chrome and noscript
        self._menus: list[bool] = []  # one per open details/dialog: True when closed
        self._style_line = 0

    def _inside(self, tags: frozenset[str]) -> bool:
        return any(self._open.get(t, 0) for t in tags)

    def _in_closed_menu(self) -> bool:
        return any(self._menus)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Record scripts, stylesheets and images; track the containers."""
        a = {k.lower(): (v or "") for k, v in attrs}
        line = self.getpos()[0]
        if tag in MENU_TAGS:
            self._menus.append("open" not in a)
        elif tag in CHROME_TAGS | {"noscript"}:
            self._open[tag] = self._open.get(tag, 0) + 1
        elif tag == "script" and PLAY_CDN_HOST in a.get("src", "").lower():
            self.facts.play_cdn.append(line)
        elif tag == "link" and "stylesheet" in a.get("rel", "").lower().split():
            href = a.get("href", "")
            if GOOGLE_FONTS_HOST in href.lower():
                self.facts.google_fonts.append(line)
            elif href:
                self.facts.stylesheets.append(href)
        elif tag == "style":
            self._style_line = line
        elif tag == "img" and not self._open.get("noscript"):
            self.facts.images.append(
                Image(line, a, self._in_closed_menu(), self._inside(CHROME_TAGS))
            )

    def handle_endtag(self, tag: str) -> None:
        """Close a tracked container."""
        if tag in MENU_TAGS and self._menus:
            self._menus.pop()
        elif self._open.get(tag):
            self._open[tag] -= 1
        if tag == "style":
            self._style_line = 0

    def handle_data(self, data: str) -> None:
        """Read an inline ``<style>`` for fonts."""
        if not self._style_line:
            return
        for m in _GOOGLE_IMPORT_RE.finditer(data):
            self.facts.google_fonts.append(self._style_line + data.count("\n", 0, m.start()))
        for line in font_faces_without_display(data):
            self.facts.font_faces.append(self._style_line + line - 1)


def scan(text: str) -> SpeedFacts:
    """Parse one HTML document and return its :class:`SpeedFacts`."""
    scanner = SpeedScanner()
    scanner.feed(text)
    scanner.close()
    return scanner.facts


def font_faces_without_display(css: str) -> list[int]:
    """The 1-indexed lines of the ``@font-face`` blocks in ``css`` lacking ``font-display``."""
    return [
        css.count("\n", 0, m.start()) + 1
        for m in _FONT_FACE_RE.finditer(css)
        if not _FONT_DISPLAY_RE.search(m.group(0))
    ]


def _width(image: Image) -> int | None:
    value = image.attrs.get("width", "").strip()
    return int(value) if value.isascii() and value.isdigit() else None


def hero(images: list[Image]) -> Image | None:
    """The image a reader sees first, or ``None`` when the page shows none."""
    for image in images:
        width = _width(image)  # an icon declares itself small
        if image.in_menu or image.in_chrome or image.attrs.get("src", "").startswith("data:"):
            continue
        if width is not None and width < HERO_MIN_WIDTH:
            continue
        return image
    return None


def audit(where: str, facts: SpeedFacts) -> list[SpeedFinding]:
    """The first-paint findings of one page, in rule order."""
    out: list[SpeedFinding] = []

    def add(rule: str, line: int, message: str, remedy: str = "") -> None:
        out.append(SpeedFinding(where, line, rule, message, remedy))

    for line in facts.play_cdn:
        add(
            "SITE020",
            line,
            "The Tailwind Play CDN compiles the CSS in the browser on every visit; "
            "Tailwind documents it for development only.",
            "npx -y tailwindcss@3.4.17 -o site.css --minify, linked just before </head>",
        )
    for line in facts.google_fonts:
        add(
            "SITE021",
            line,
            "A stylesheet from fonts.googleapis.com blocks rendering on a third origin.",
            "self-host the WOFF2 files with font-display: swap",
        )
    for line in facts.font_faces:
        add(
            "SITE022",
            line,
            FONT_DISPLAY_MESSAGE,
            "add font-display: swap",
        )
    first = hero(facts.images)
    if first is not None:
        a = first.attrs
        gaps = [k for k in ("width", "height") if not a.get(k, "").strip()]
        if a.get("fetchpriority", "").lower() != "high":
            gaps.insert(0, 'fetchpriority="high"')
        if a.get("loading", "").lower() == "lazy":
            gaps.append('loading="eager" (it is lazy)')
        if gaps:
            add(
                "SITE023",
                first.line,
                f"The hero image ({a.get('src', '?')}) lacks {', '.join(gaps)}.",
                "",
            )
    eager = [
        image
        for i, image in enumerate(facts.images)
        if image is not first
        and (image.in_menu or i >= FIRST_SCREEN_IMAGES)
        and image.attrs.get("loading", "").lower() != "lazy"
    ]
    if eager:
        lines = ", ".join(str(image.line) for image in eager[:5]) + (" …" if len(eager) > 5 else "")
        add(
            "SITE024",
            eager[0].line,
            f"{len(eager)} image(s) past the first {FIRST_SCREEN_IMAGES} or inside a closed menu "
            f"load at once (lines {lines}); they compete with the hero.",
            'add loading="lazy" decoding="async"',
        )
    return out


def _local_sheet(page: Path, href: str, root: Path | None) -> Path | None:
    """The file a stylesheet ``href`` of ``page`` names on disk, or ``None``."""
    parts = urllib.parse.urlsplit(href)
    if parts.scheme or parts.netloc or not parts.path:
        return None
    path = urllib.parse.unquote(parts.path)
    if path.startswith("/"):
        return (root / path.lstrip("/")) if root else None
    return page.parent / path


def audit_linked_font_faces(pages: list[Path], root: Path | None = None) -> list[SpeedFinding]:
    """``SITE022`` for the local stylesheets the pages link, each file once.

    A remote or missing stylesheet is skipped: ``SITE021`` or the server
    owns it. ``root`` resolves an ``href`` that starts with ``/``.
    """
    seen: set[Path] = set()
    out: list[SpeedFinding] = []
    for page in pages:
        try:
            facts = scan(page.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        for href in facts.stylesheets:
            sheet = _local_sheet(page, href, root)
            if sheet is None or not sheet.is_file() or sheet.resolve() in seen:
                continue
            seen.add(sheet.resolve())
            css = sheet.read_text(encoding="utf-8", errors="replace")
            for line in font_faces_without_display(css):
                out.append(
                    SpeedFinding(
                        str(sheet),
                        line,
                        "SITE022",
                        FONT_DISPLAY_MESSAGE,
                        "add font-display: swap",
                    )
                )
    return out
