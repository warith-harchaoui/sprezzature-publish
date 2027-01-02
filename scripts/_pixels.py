#!/usr/bin/env python3
"""
_pixels
=======

The image rules that need the file on disk: its pixels against the box the
page draws it in. ``_speed`` reads the HTML alone; this module opens the
images it names, with Pillow, which reads a header and never decodes the
whole picture to learn a size.

Three rules for ``audit_site``, all warnings:

``SITE025`` **HiDPI.** A raster ``<img>`` whose file is narrower than twice
its declared ``width``, with no ``srcset`` that makes up for it. A 2x screen
(every recent phone, every Retina laptop) draws each CSS pixel with four
device pixels; a file at 1x is upscaled and reads soft. An SVG is exempt:
it has no pixels to run out of.
``SITE026`` **Layout shift.** An ``<img>`` whose ``width`` and ``height``
disagree with the file's own ratio by more than :data:`RATIO_TOLERANCE`.
The browser reserves the box the attributes describe, then the picture
arrives in another shape and the text under it moves (CLS, Cumulative
Layout Shift, the Core Web Vitals measure of this). Under ``height: auto``
the image is also stretched until it loads.
``SITE027`` **Open Graph card.** A local ``og:image`` smaller than
:data:`OG_MIN` (1200 x 630, the size Facebook, LinkedIn and Slack recommend
for the large card) or far from its 1.91:1 ratio, which the scrapers crop.

One builder for ``md_to_html``: :func:`dress_images` writes, on every local
image of a converted page, the three things the rules ask for, so a page
this package builds never trips them:

* ``width`` and ``height`` from the file (halved for an ``@2x`` file); a
  ``srcset`` pairs ``name.png`` with a sibling ``name@2x.png``;
* ``loading="lazy"`` and ``decoding="async"`` past the first image;
* a placeholder, the role BlurHash plays, without its decoder script: a
  picture of :data:`PLACEHOLDER_SIDE` pixels on its long side, inlined as a
  ``data:`` URI in the image's CSS background. The browser stretches it
  with a smooth filter, which is the blur; the real image paints over
  it when it arrives. A few hundred bytes per image, no JavaScript.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import base64
import html
import io
import re
import urllib.parse
from pathlib import Path
from typing import NamedTuple

import _speed as speed

#: The rule ids this module emits, in report order.
RULES: tuple[str, ...] = ("SITE025", "SITE026", "SITE027")

#: The device pixel ratio a raster image is checked against.
HIDPI_RATIO = 2

#: Relative gap between the declared ratio and the file's beyond which the
#: box the browser reserves is the wrong shape.
RATIO_TOLERANCE = 0.02

#: The large-card size of the Open Graph scrapers, in pixels.
OG_MIN: tuple[int, int] = (1200, 630)

#: The Open Graph card's ratio, with how far from it a crop starts to bite.
OG_RATIO = 1.91
OG_RATIO_TOLERANCE = 0.1

#: Long side, in pixels, of the inlined placeholder.
PLACEHOLDER_SIDE = 16

#: Suffixes Pillow reads that carry pixels. SVG is vector and exempt.
RASTER_SUFFIXES: frozenset[str] = frozenset(
    {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".bmp", ".tif", ".tiff"}
)

_IMG_RE = re.compile(r"<img\b[^>]*>", re.I)
_ATTR_RE = re.compile(r'([\w:-]+)\s*=\s*"([^"]*)"')


class PixelFinding(NamedTuple):
    """One finding; ``audit_site`` turns it into its own ``Finding``."""

    path: str
    line: int
    rule: str
    message: str
    remedy: str


def image_size(path: Path) -> tuple[int, int] | None:
    """The pixel size of a raster file, or ``None`` when it is not one."""
    if path.suffix.lower() not in RASTER_SUFFIXES or not path.is_file():
        return None
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError:  # the audit runs on a bare machine: these rules step aside
        return None
    try:
        with Image.open(path) as im:
            return im.size
    except (OSError, UnidentifiedImageError):
        return None


def local_file(page: Path, src: str, root: Path | None) -> Path | None:
    """The file an image ``src`` of ``page`` names on disk, or ``None``."""
    if src.startswith("data:"):
        return None
    return speed._local_sheet(page, src, root)


def _int(value: str) -> int | None:
    value = value.strip()
    return int(value) if value.isascii() and value.isdigit() and int(value) > 0 else None


def srcset_covers(srcset: str, width: int) -> bool:
    """Whether a ``srcset`` offers a 2x candidate for a box ``width`` wide."""
    for candidate in srcset.split(","):
        parts = candidate.split()
        if len(parts) < 2:
            continue
        descriptor = parts[-1].lower()
        try:
            if descriptor.endswith("x") and float(descriptor[:-1]) >= HIDPI_RATIO:
                return True
            if descriptor.endswith("w") and int(descriptor[:-1]) >= HIDPI_RATIO * width:
                return True
        except ValueError:
            continue
    return False


def audit_page_pixels(page: Path, text: str, root: Path | None) -> list[PixelFinding]:
    """``SITE025`` and ``SITE026`` for the local images of one page."""
    out: list[PixelFinding] = []
    for image in speed.scan(text).images:
        a = image.attrs
        file = local_file(page, a.get("src", ""), root)
        size = image_size(file) if file else None
        if size is None:
            continue
        real_w, real_h = size
        width, height = _int(a.get("width", "")), _int(a.get("height", ""))
        if width and real_w < HIDPI_RATIO * width and not srcset_covers(a.get("srcset", ""), width):
            out.append(
                PixelFinding(
                    str(page),
                    image.line,
                    "SITE025",
                    f"{a.get('src')} is {real_w} px wide for a {width} px box: "
                    f"soft on a {HIDPI_RATIO}x (HiDPI) screen.",
                    f"export it at {HIDPI_RATIO * width} px, or add "
                    f'srcset="… 1x, …@{HIDPI_RATIO}x… {HIDPI_RATIO}x"',
                )
            )
        if width and height:
            declared, actual = width / height, real_w / real_h
            if abs(declared - actual) / actual > RATIO_TOLERANCE:
                out.append(
                    PixelFinding(
                        str(page),
                        image.line,
                        "SITE026",
                        f"{a.get('src')} declares {width}x{height}, the file is "
                        f"{real_w}x{real_h}: the reserved box has the wrong shape "
                        "and the text moves when it loads.",
                        f'width="{width}" height="{round(width * real_h / real_w)}"',
                    )
                )
    return out


def og_image_file(og_image: str, page: Path, root: Path | None) -> Path | None:
    """The file on disk behind an ``og:image`` URL, or ``None``.

    An absolute URL is mapped onto ``root`` by its path: the audited folder
    is the site that URL serves.
    """
    parts = urllib.parse.urlsplit(og_image.strip())
    if parts.scheme in ("http", "https"):
        if root is None or not parts.path:
            return None
        return root / urllib.parse.unquote(parts.path).lstrip("/")
    return local_file(page, og_image.strip(), root)


def audit_og_image(page: Path, og_image: str, root: Path | None) -> list[PixelFinding]:
    """``SITE027`` for one page's ``og:image``, when its file is on disk."""
    file = og_image_file(og_image, page, root) if og_image.strip() else None
    size = image_size(file) if file else None
    if size is None:
        return []
    w, h = size
    small = w < OG_MIN[0] or h < OG_MIN[1]
    off = abs(w / h - OG_RATIO) / OG_RATIO > OG_RATIO_TOLERANCE
    if not (small or off):
        return []
    why = f"{w}x{h}" + (f", under {OG_MIN[0]}x{OG_MIN[1]}" if small else "")
    why += f", ratio {w / h:.2f} for the card's {OG_RATIO}" if off else ""
    return [
        PixelFinding(
            str(page),
            0,
            "SITE027",
            f"og:image is {why}: the shared card is blurred or cropped.",
            f"export a {OG_MIN[0]}x{OG_MIN[1]} image",
        )
    ]


# ── The builder side ───────────────────────────────────────────────────────


def placeholder(path: Path) -> str | None:
    """A ``data:`` URI of a tiny version of ``path``, or ``None``."""
    if image_size(path) is None:
        return None
    from PIL import Image, features

    with Image.open(path) as im:
        small = im.convert("RGB")
        small.thumbnail((PLACEHOLDER_SIDE, PLACEHOLDER_SIDE))
        buf = io.BytesIO()
        kind = "webp" if features.check("webp") else "png"
        small.save(buf, format=kind.upper())
    return f"data:image/{kind};base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def twin_2x(path: Path) -> Path | None:
    """The ``name@2x.ext`` sibling of ``name.ext``, when it exists."""
    twin = path.with_name(f"{path.stem}@2x{path.suffix}")
    return twin if twin.is_file() else None


def _dress_one(tag: str, base_dir: Path, first: bool) -> str:
    """One ``<img>`` tag with its size, loading hints and placeholder."""
    attrs = dict(_ATTR_RE.findall(tag))
    src = html.unescape(attrs.get("src", ""))
    if not src or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:|^//", src):
        return tag  # remote or inline: its pixels are not here to read
    file = base_dir / urllib.parse.unquote(src.split("?")[0].split("#")[0])
    size = image_size(file)
    if size is None:
        return tag
    w, h = size
    add: dict[str, str] = {}
    twin = twin_2x(file)
    if file.stem.endswith("@2x"):
        w, h = w // 2, h // 2
    elif twin is not None and "srcset" not in attrs:
        twin_src = src.rsplit("/", 1)
        # Quoted: in a srcset, a space ends the URL.
        twin_src[-1] = urllib.parse.quote(twin.name, safe="@")
        add["srcset"] = f"{src} 1x, {'/'.join(twin_src)} 2x"
    if "width" not in attrs and "height" not in attrs:
        add["width"], add["height"] = str(w), str(h)
    if not first:
        add.setdefault("loading", attrs.get("loading", "lazy"))
        add.setdefault("decoding", attrs.get("decoding", "async"))
    blur = placeholder(file)
    if blur and "style" not in attrs:
        add["style"] = f"background:url({blur}) center/cover no-repeat"
    extra = "".join(
        f' {k}="{html.escape(v, quote=True)}"' for k, v in add.items() if k not in attrs
    )
    end = tag.rstrip(">").rstrip("/").rstrip()
    return f"{end}{extra}{' /' if tag.endswith('/>') else ''}>"


def images_left_behind(body_html: str, out_dir: Path) -> list[str]:
    """The relative images of a page that do not sit beside it in ``out_dir``.

    The pages are written, their images are not: a page built into ``site/``
    from ``docs/`` shows a broken picture until ``docs/images`` is copied too.
    """
    missing: list[str] = []
    for tag in _IMG_RE.findall(body_html):
        src = html.unescape(dict(_ATTR_RE.findall(tag)).get("src", ""))
        if not src or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:|^/", src):
            continue
        rel = urllib.parse.unquote(src.split("?")[0].split("#")[0])
        if not (out_dir / rel).is_file() and rel not in missing:
            missing.append(rel)
    return missing


def dress_images(body_html: str, base_dir: Path) -> str:
    """Give every local raster ``<img>`` of ``body_html`` its size and placeholder.

    ``base_dir`` is the folder the Markdown source sits in, which is where
    its relative image paths point. A remote, inline, missing or vector
    image is left as written.
    """
    seen = {"first": True}

    def _sub(m: re.Match[str]) -> str:
        first, seen["first"] = seen["first"], False
        return _dress_one(m.group(0), base_dir, first)

    return _IMG_RE.sub(_sub, body_html)


def audit_pixels(
    pages: list[Path], root: Path | None, og_images: dict[Path, str]
) -> list[PixelFinding]:
    """Every pixel finding of a site on disk, page by page."""
    out: list[PixelFinding] = []
    for page in pages:
        try:
            text = page.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        out.extend(audit_page_pixels(page, text, root))
        out.extend(audit_og_image(page, og_images.get(page, ""), root))
    return out
