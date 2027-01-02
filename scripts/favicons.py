#!/usr/bin/env python3
"""
favicons
========

Generate the complete favicon / app-icon set from a single logo image.

Modern browsers and operating systems consume only a handful of icon
formats; this script produces exactly that handful and skips the legacy
zoo (70/72/114/144/152 px PNGs that nobody requests anymore).

Output (relative to ``--out``, default ``./public``)
----------------------------------------------------
=============================  ==========================================
File                           Purpose
=============================  ==========================================
``favicon.svg``                Preferred favicon for modern browsers
                               (copied verbatim when the input is SVG).
``favicon.ico``                Multi-resolution 16/32/48 px ICO.
``favicon-16.png``             Browser tab fallback for very small sizes.
``favicon-32.png``             Browser tab fallback for normal sizes.
``favicon-48.png``             Browser tab fallback for high-DPI sizes.
``apple-touch-icon.png``       180 × 180 PNG, opaque, NO rounded corners
                               (the OS adds them).
``icon-192.png``               PWA install icon (Android etc.).
``icon-512.png``               PWA install icon at high resolution.
``icon-maskable-512.png``      PWA maskable variant — artwork inside the
                               manifest's safe circle (see MASKABLE_SAFE).
``site.webmanifest``           Minimal PWA manifest.
``head.html``                  Drop-in ``<link>`` and ``<meta>`` tags.
=============================  ==========================================

Usage
-----
::

    # Most common: a single PNG logo with a light background
    python favicons.py logo.png --out public --name "Site name" --bg "#FFFFFF"

    # SVG source with a PNG fallback for the raster variants
    python favicons.py logo.svg --raster logo-1024.png --out public

    # Brand-tinted theme color
    python favicons.py logo.png --bg "#FFFFFF" \\
                                --theme-light "#FFFFFF" \\
                                --theme-dark "#000000"

Notes
-----
* Requires Python 3.10+ and ``Pillow >= 10``.
* W3C / current best practice:

  * SVG is the preferred favicon format; rasters are fallback.
  * apple-touch-icon should be opaque; transparent edges get clipped
    by the OS.
  * Maskable icons reserve the central 80 % (40 % radius from center).
  * ``<meta name="theme-color">`` matches the favicon's background for
    both color schemes.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import json
import math
import re
import shutil
import sys
from pathlib import Path as _PathHelper

sys.path.insert(0, str(_PathHelper(__file__).resolve().parent))
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import click  # noqa: E402
from _click import run_command, sprezzature_command  # noqa: E402

from sprezzature_publish._contract import guard  # noqa: E402

try:
    from PIL import Image
except ImportError as _exc:  # pragma: no cover - dependency guard
    raise SystemExit(
        "the icon set needs Pillow, a base dependency, so this install is broken: "
        "pip install 'sprezzature-publish'"
    ) from _exc

# ── Module-level configuration ────────────────────────────────────────────────

#: PNG variant sizes a modern site actually serves.
PNG_SIZES: tuple[int, ...] = (16, 32, 48, 192, 512)

#: Side length of the apple-touch-icon, in pixels.
APPLE_TOUCH_SIZE: int = 180

#: Side length of the maskable icon, in pixels.
MASKABLE_SIZE: int = 512

#: Fraction of the maskable canvas the artwork may occupy, derived rather
#: than chosen.
#:
#: The W3C Web Application Manifest defines the safe zone as *"a circle with
#: center point in the center of the icon and with a radius of 2/5 (40%) of
#: the icon size"*, and says the user agent *"MAY apply a mask of any size,
#: making any pixels that are more than 2/5ths of the image size […] away
#: from the center […] transparent"*.
#: https://www.w3.org/TR/appmanifest/#icon-masks
#:
#: A centred *square* of side 0.8·S has its corners 0.566·S from the centre —
#: outside that circle, and therefore maskable away. This was 0.8, with a
#: docstring promising the artwork stayed "fully visible"; the two could not
#: both be true. The largest centred square that fits *inside* the safe
#: circle has half-diagonal equal to the radius, so its side is
#: ``sqrt(2) · 0.4 · S``.
MASKABLE_SAFE: float = math.sqrt(2) * 0.4  # ≈ 0.5657

#: Resolutions embedded in the multi-resolution ``favicon.ico``.
ICO_SIZES: tuple[int, ...] = (16, 32, 48)


# ── Argument-parsing helpers ────────────────────────────────────────────────


def parse_hex(s: str) -> tuple[int, int, int]:
    """
    Parse a 3- or 6-digit hex color into an ``(R, G, B)`` triple.

    Parameters
    ----------
    s : str
        Hex color, with or without a leading ``#``. Both ``#fff`` and
        ``#ffffff`` are accepted.

    Returns
    -------
    tuple of int
        Three integers in ``[0, 255]``.

    Raises
    ------
    click.BadParameter
        When the string is not a valid hex color. A usage error, so
        the command exits 2 with the message rather than a traceback.
    """
    given = s
    s = s.lstrip("#").strip()
    if len(s) == 3:
        # Expand shorthand: ``f00`` → ``ff0000``.
        s = "".join(c * 2 for c in s)
    if len(s) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", s):
        raise click.BadParameter(f"Bad hex color: {given!r}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


# ── Image loading + resizing ────────────────────────────────────────────────


def open_source(path: Path, *, raster_given: bool = False) -> tuple[Image.Image, bool]:
    """
    Open the source image as RGBA.

    Parameters
    ----------
    path : Path
        Source image path. Either a raster (PNG/JPG/WebP) or an ``.svg`` file.

    Returns
    -------
    tuple of (Image.Image, bool)
        The image and a flag indicating whether the source was SVG.
        For SVG, the returned image is a 1×1 placeholder — the caller must
        provide a separate ``--raster`` source for the PNG variants because
        Pillow does not natively rasterize SVG.
    """
    if path.suffix.lower() == ".svg":
        # Pillow does not rasterize SVG. We honor the SVG path by copying it
        # for ``favicon.svg`` and ask the user for a PNG via ``--raster``.
        if not raster_given:
            sys.stderr.write(
                "Input is SVG. The .svg will be copied as favicon.svg, but raster\n"
                "variants need a PNG source. Run again with --raster <png-path>.\n"
            )
        return Image.new("RGBA", (1, 1)), True
    im = Image.open(path).convert("RGBA")
    return im, False


def resize_square(im: Image.Image, size: int) -> Image.Image:
    """
    Downscale ``im`` to fit a ``size``×``size`` transparent canvas, centered.

    The longer edge is scaled to ``size`` and the artwork is pasted onto a
    fresh RGBA canvas. Aspect ratio is preserved; the unused area stays
    transparent.

    Parameters
    ----------
    im : Image.Image
        Source image (any mode; RGBA recommended).
    size : int
        Side length of the output canvas, in pixels.

    Returns
    -------
    Image.Image
        New RGBA image of side ``size``.
    """
    src = _fit(im, size)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(src, ((size - src.width) // 2, (size - src.height) // 2), src)
    return canvas


def _fit(im: Image.Image, size: int) -> Image.Image:
    """
    ``im`` scaled so its longer edge is ``size``, up as well as down.

    ``thumbnail`` only shrinks: a 32-pixel logo stayed 32 pixels in the
    middle of the 512 canvas, and the installed app showed a speck.
    """
    scale = size / max(im.width, im.height)
    target = (max(1, round(im.width * scale)), max(1, round(im.height * scale)))
    return im.resize(target, Image.Resampling.LANCZOS)


def flatten_on(bg: tuple[int, int, int], im: Image.Image) -> Image.Image:
    """
    Composite an RGBA image over a solid background, returning RGB.

    Used for icons that must be opaque (apple-touch-icon, maskable).

    Parameters
    ----------
    bg : tuple of int
        RGB background color.
    im : Image.Image
        Foreground RGBA image.

    Returns
    -------
    Image.Image
        RGB image with the foreground composited over ``bg``.
    """
    base = Image.new("RGB", im.size, bg)
    # Pillow ignores ``mask`` when the source has no alpha channel, so this
    # works for RGB inputs too.
    base.paste(im, mask=im.split()[-1] if im.mode == "RGBA" else None)
    return base


def make_maskable(im: Image.Image, bg: tuple[int, int, int]) -> Image.Image:
    """
    Build a maskable PWA icon at :data:`MASKABLE_SIZE` square.

    The artwork is placed in the central :data:`MASKABLE_SAFE` fraction of
    the canvas; the rest is solid ``bg``. That fraction is the largest
    centred square fitting inside the spec's safe-zone *circle*, so the
    claim this docstring makes is one the geometry supports: the user agent
    may clip the canvas to any shape it likes and the artwork survives
    whole.

    The cost is a visibly smaller logo than the square-bleed convention most
    generators use. That convention is not wrong about the common case — a
    round mask is the usual one — but it leaves the corners of the artwork
    at the user agent's discretion, and the spec is explicit that they are.

    See https://www.w3.org/TR/appmanifest/#icon-masks.

    Parameters
    ----------
    im : Image.Image
        Source artwork.
    bg : tuple of int
        RGB background color for the bleed area.

    Returns
    -------
    Image.Image
        RGB image of side :data:`MASKABLE_SIZE`.
    """
    canvas = Image.new("RGB", (MASKABLE_SIZE, MASKABLE_SIZE), bg)
    inner: int = int(MASKABLE_SIZE * MASKABLE_SAFE)
    fit = _fit(im, inner)
    pad: tuple[int, int] = (
        (MASKABLE_SIZE - fit.width) // 2,
        (MASKABLE_SIZE - fit.height) // 2,
    )
    canvas.paste(fit, pad, fit if fit.mode == "RGBA" else None)
    return canvas


# ── Manifest + HTML head ────────────────────────────────────────────────────


def write_manifest(
    out_dir: Path,
    name: str,
    short: str,
    bg_hex: str,
    theme_hex: str,
) -> None:
    """
    Write a minimal ``site.webmanifest`` for PWA install support.

    Parameters
    ----------
    out_dir : Path
        Directory to write into.
    name : str
        Full app name (manifest ``name`` field).
    short : str
        Short app name (manifest ``short_name`` field).
    bg_hex : str
        Background color in hex (manifest ``background_color`` field).
    theme_hex : str
        Theme color in hex (manifest ``theme_color`` field).
    """
    manifest: dict = {
        "name": name,
        "short_name": short or name,
        "icons": [
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"},
            {
                "src": "/icon-maskable-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
        "background_color": bg_hex,
        "theme_color": theme_hex,
        "display": "standalone",
        "start_url": "/",
    }
    (out_dir / "site.webmanifest").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def write_head_snippet(
    out_dir: Path,
    theme_hex_light: str,
    theme_hex_dark: str,
    has_svg: bool,
) -> None:
    """
    Write a drop-in ``head.html`` snippet with the link + meta tags.

    Parameters
    ----------
    out_dir : Path
        Directory to write into.
    theme_hex_light : str
        ``theme-color`` value for ``prefers-color-scheme: light``.
    theme_hex_dark : str
        ``theme-color`` value for ``prefers-color-scheme: dark``.
    has_svg : bool
        Whether a ``favicon.svg`` is being shipped (controls the first link).
    """
    snippet: list[str] = []
    if has_svg:
        snippet.append('<link rel="icon" href="/favicon.svg" type="image/svg+xml">')
    snippet.extend(
        [
            '<link rel="icon" href="/favicon.ico" sizes="any">',
            '<link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">',
            '<link rel="icon" href="/favicon-16.png" sizes="16x16" type="image/png">',
            '<link rel="apple-touch-icon" href="/apple-touch-icon.png" sizes="180x180">',
            '<link rel="manifest" href="/site.webmanifest">',
            f'<meta name="theme-color" content="{theme_hex_light}" media="(prefers-color-scheme: light)">',
            f'<meta name="theme-color" content="{theme_hex_dark}" media="(prefers-color-scheme: dark)">',
        ]
    )
    (out_dir / "head.html").write_text("\n".join(snippet) + "\n", encoding="utf-8")


# ── CLI entry point ─────────────────────────────────────────────────────────


@sprezzature_command(
    "sprezzature-publish-icons",
    help="Generate the full favicon / PWA / Apple-touch icon set "
    "(including site.webmanifest and a paste-ready head.html) "
    "from a single source logo.",
    epilog="\b\n"
    "Examples:\n"
    "  sprezzature-publish-icons logo.svg --raster logo.png --out public --name 'Project'\n"
    "  sprezzature-publish-icons logo.png --bg '#ffffff' --theme-dark '#000000'\n",
)
@click.argument("source", type=click.Path(path_type=Path))
@click.option(
    "--raster",
    type=click.Path(path_type=Path),
    default=None,
    help="If --source is SVG, use this PNG for raster outputs.",
)
@click.option(
    "--out",
    type=click.Path(path_type=Path),
    default=Path("public"),
    help="Output directory. Default: ./public",
)
@click.option(
    "--name",
    default="App",
    help="Long name in the webmanifest.",
)
@click.option(
    "--short-name",
    "short_name",
    default=None,
    help="Short name in the webmanifest.",
)
@click.option(
    "--bg",
    default="#FFFFFF",
    help="Solid background for opaque icons (apple-touch, maskable).",
)
@click.option(
    "--theme-light",
    "theme_light",
    default=None,
    help="theme-color for prefers-color-scheme: light. Default: --bg",
)
@click.option(
    "--theme-dark",
    "theme_dark",
    default="#000000",
    help="theme-color for prefers-color-scheme: dark.",
)
def _cli(**options: Any) -> int:
    """Click command body: the flags arrive as keywords, the work is :func:`_run`."""
    return _run(SimpleNamespace(**options))


def main(argv: list[str] | None = None) -> int:
    """
    Generate the favicon set end-to-end.

    Parameters
    ----------
    argv : list of str or None, optional
        Arguments to parse. ``None`` reads ``sys.argv``.

    Returns
    -------
    int
        Process exit code; ``0`` on success, ``2`` on a usage error.
    """
    return guard(lambda: run_command(_cli, argv), as_json=False)


def _note(*parts: object) -> None:
    """A progress line, on stderr: stdout carries a command's result alone (lot 7)."""
    print(*parts, file=sys.stderr)


def _run(args: SimpleNamespace) -> int:
    """Write the icon set the parsed flags describe; return the exit code."""

    # Parse colors once.
    bg: tuple[int, int, int] = parse_hex(args.bg)
    theme_light: str = args.theme_light or args.bg
    theme_dark: str = args.theme_dark
    # Both land in an attribute of head.html and in the manifest: a value
    # that is not a colour was written there as given, markup included.
    parse_hex(theme_light)
    if theme_dark:
        parse_hex(theme_dark)
    if not args.source.is_file():
        raise click.BadParameter(f"no such file: {args.source}", param_hint="SOURCE")
    if args.raster is not None and not args.raster.is_file():
        raise click.BadParameter(f"no such file: {args.raster}", param_hint="--raster")
    args.out.mkdir(parents=True, exist_ok=True)

    source_im, is_svg = open_source(args.source, raster_given=args.raster is not None)
    if is_svg and not args.raster:
        # The SVG path is preserved but the raster pipeline needs a PNG.
        shutil.copyfile(args.source, args.out / "favicon.svg")
        sys.stderr.write(
            "Wrote favicon.svg only. Re-run with --raster <png-path> to also produce the PNGs.\n"
        )
        return 0

    # Copy the SVG verbatim when present, then pick the raster source.
    if is_svg:
        shutil.copyfile(args.source, args.out / "favicon.svg")
    raster_im: Image.Image = (
        Image.open(args.raster or args.source).convert("RGBA") if is_svg else source_im
    )

    # Standard PNG sizes (transparent). Sizes ≥ 192 land under
    # ``icon-NNN.png``; smaller sizes land under ``favicon-NN.png``.
    for size in PNG_SIZES:
        im = resize_square(raster_im, size)
        out_path = (
            args.out / f"icon-{size}.png" if size >= 192 else args.out / f"favicon-{size}.png"
        )
        im.save(out_path, format="PNG", optimize=True)

    # Multi-resolution ICO. Pillow handles the embedding when ``sizes=`` is set.
    ico_im = resize_square(raster_im, max(ICO_SIZES))
    ico_im.save(args.out / "favicon.ico", sizes=[(s, s) for s in ICO_SIZES])

    # apple-touch-icon: opaque, no rounded corners (the OS adds them).
    touch = flatten_on(bg, resize_square(raster_im, APPLE_TOUCH_SIZE))
    touch.save(args.out / "apple-touch-icon.png", format="PNG", optimize=True)

    # Maskable PWA icon — content in the central 80 %.
    masked = make_maskable(raster_im, bg)
    masked.save(args.out / "icon-maskable-512.png", format="PNG", optimize=True)

    # Manifest + ready-to-paste HTML head snippet.
    write_manifest(args.out, args.name, args.short_name or args.name, args.bg, theme_light)
    write_head_snippet(args.out, theme_light, theme_dark, has_svg=is_svg)

    _note(f"→ Wrote favicon set to {args.out}/")
    _note(f"  Paste {args.out}/head.html into your <head>.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
