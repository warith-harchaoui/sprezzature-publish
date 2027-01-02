#!/usr/bin/env python3
"""
md_to_html
==========

Single-file Markdown → HTML converter that integrates the sprezzature skill's
output rules: vanilla JS + Tailwind (Play CDN for the prototype path) +
the three-Roboto typography rule (Roboto / Roboto Serif / Roboto Mono)
+ dark-mode peer.

Two behaviours that distinguish this from a plain Markdown → HTML pipe:

1. **LaTeX renders via KaTeX**, loaded from the CDN by default. KaTeX
   handles single-line display math, multi-line ``align`` /
   ``aligned`` / ``gather`` environments, and inline ``$ … $``. For an
   offline build, pass ``--katex-base path/to/local/katex/`` to point
   at a self-hosted bundle.

2. **sprezzature-skill HTML shell.** Sticky header, three-state theme switch
   (Auto / Light / Dark) persisted in ``localStorage``, semantic
   surface tokens, focus rings, ``prefers-reduced-motion`` guards. The
   shell is the same one used by ``4ml-new/public/index.html``.

A Mermaid block is not drawn: it stays on the page as code, and the file's
result says so, with what to do instead (the same advice as lint's ``MMD001``).

Usage
-----
::

    python scripts/md_to_html.py README.md --out site/
    python scripts/md_to_html.py docs/ --out site/ --title "Project docs"
    python scripts/md_to_html.py README.md --out site/ --katex-base /static/katex/

Exit code
---------
* 0 — every input file converted successfully.
* 1 — one or more conversions failed.

Notes
-----
* Python 3.10+. Requires the ``markdown`` PyPI package (small, MIT).

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import html
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import click  # noqa: E402
from _click import run_command, sprezzature_command  # noqa: E402

from sprezzature_publish._contract import guard  # noqa: E402

# Reuse the fenced-block extractor from the linter so both tools agree on
# what a Mermaid block looks like and on what to say about one.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _narrate  # noqa: E402
import _pixels  # noqa: E402
import _readalong  # noqa: E402
from _lang import detect_text_language  # noqa: E402
from _mdtext import markdown_summary, markdown_title, read_source, split_frontmatter  # noqa: E402
from lint_markdown import MERMAID_ADVICE, fenced_blocks, is_mermaid_fence  # noqa: E402

#: Where KaTeX loads from unless ``--katex-base`` says otherwise.
KATEX_CDN_BASE = "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/"

PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="{lang}" dir="{direction}" data-color-scheme="light">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="color-scheme" content="light dark">
  <title>{title}</title>
  <script>
    // Before the first paint: the theme switch below is a module, deferred,
    // and a reader in dark mode saw a white page flash first.
    (function(){{ var m='auto'; try {{ m=localStorage.getItem('sprezzature-md-color-scheme')||'auto'; }} catch(e) {{}}
      if (m!=='light' && m!=='dark') m = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
      document.documentElement.setAttribute('data-color-scheme', m); }})();
  </script>
  <meta name="description" content="{description}">

  <!-- PROTOTYPE: Tailwind Play CDN. For production, swap to Tailwind CLI / Vite. -->
  <script src="https://cdn.tailwindcss.com?plugins=typography,forms"></script>
  <script>
    tailwind.config = {{
      darkMode: ['class', '[data-color-scheme="dark"]'],
      theme: {{ extend: {{
        fontFamily: {{
          sans:  ['Roboto', '-apple-system', 'BlinkMacSystemFont',
                  '"Segoe UI"', 'system-ui', 'sans-serif'],
          serif: ['Roboto Serif', 'Georgia', 'Cambria', 'serif'],
          mono:  ['Roboto Mono', 'ui-monospace', 'SFMono-Regular',
                  'Menlo', 'Consolas', 'monospace'],
        }},
        colors: {{
          'brand-blue': '#0091FF',
        }},
      }} }},
    }};
  </script>

  <!-- KaTeX (LaTeX rendering). Loads from {katex_base}. -->
  <link rel="stylesheet" href="{katex_base}katex.min.css">
  <script defer src="{katex_base}katex.min.js"></script>
  <script defer src="{katex_base}contrib/auto-render.min.js"
          onload="renderMathInElement(document.body, {{
            delimiters: [
              {{left: '$$', right: '$$', display: true}},
              {{left: '$',  right: '$',  display: false}},
              {{left: '\\\\(', right: '\\\\)', display: false}},
              {{left: '\\\\[', right: '\\\\]', display: true}},
            ],
            throwOnError: false,
          }});"></script>

  <style>
    :root {{
      --surface-primary: #ffffff; --surface-secondary: #f5f5f7;
      --label-primary: #1d1d1f; --label-secondary: #515154;
      --separator: #d2d2d7;
    }}
    [data-color-scheme="dark"] {{
      --surface-primary: #1c1c1e; --surface-secondary: #2c2c2e;
      --label-primary: #f5f5f7; --label-secondary: #a1a1a6;
      --separator: #38383a;
    }}
    html, body {{ background: var(--surface-primary); color: var(--label-primary); }}
    .label-2 {{ color: var(--label-secondary); }}
    .border-sep {{ border-color: var(--separator); }}
    .surface-2 {{ background: var(--surface-secondary); }}
    main img {{ max-width: 100%; height: auto; }}
    @media (prefers-reduced-motion: reduce) {{
      *, *::before, *::after {{
        animation-duration: 0.01ms !important;
        transition-duration: 0.01ms !important;
        scroll-behavior: auto !important;
      }}
    }}
  </style>
{readalong_head}
</head>
<body class="font-sans antialiased text-[16px] leading-relaxed">

  <header class="sticky top-0 z-30 border-b border-sep" style="background:var(--surface-primary)">
    <div class="mx-auto flex w-full max-w-3xl items-center gap-3 px-4 py-3">
      <a href="#top" class="font-semibold">{site_name}</a>
      <button id="theme-toggle" type="button"
              class="ml-auto inline-flex h-11 min-w-11 items-center justify-center rounded-full surface-2 px-3 text-[14px] font-medium
                     focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-blue focus-visible:ring-offset-2"
              aria-label="Colour scheme: Auto">
        <span id="theme-toggle-label">Auto</span>
      </button>
    </div>
  </header>

  <main id="top" class="mx-auto w-full max-w-3xl px-4 py-10 prose prose-lg dark:prose-invert">
{body}
  </main>

  <script type="module">
    const KEY='sprezzature-md-color-scheme', MODES=['auto','light','dark'];
    const root=document.documentElement, btn=document.getElementById('theme-toggle'),
          lbl=document.getElementById('theme-toggle-label');
    const mql=window.matchMedia('(prefers-color-scheme: dark)');
    function apply(m){{
      root.setAttribute('data-color-scheme', m==='auto' ? (mql.matches?'dark':'light') : m);
      const name = m[0].toUpperCase()+m.slice(1);
      lbl.textContent = name; btn.setAttribute('aria-label', 'Colour scheme: '+name);
    }}
    // Storage throws in a private window or with site data blocked; the
    // switch then works for the visit and forgets, rather than dying.
    function cur(){{ let s=null; try {{ s=localStorage.getItem(KEY); }} catch(e) {{}} return MODES.includes(s)?s:(btn.dataset.mode||'auto'); }}
    apply(cur());
    btn.addEventListener('click', () => {{
      const n = MODES[(MODES.indexOf(cur())+1) % MODES.length];
      btn.dataset.mode = n; try {{ localStorage.setItem(KEY, n); }} catch(e) {{}} apply(n);
    }});
    mql.addEventListener('change', () => {{ if (cur()==='auto') apply('auto'); }});
  </script>

</body>
</html>
"""


@dataclass
class Conversion:
    """Result of converting one Markdown file: source, destination, success flag, message."""

    src: Path
    dst: Path
    ok: bool
    message: str


def _attach_readalong(
    body_html: str, *, src: Path, out_dir: Path, narration_dir: Path, lang: str
) -> tuple[str, str]:
    """Wrap the page's sentences and build its player.

    Returns the body and the markup for the document head. Raises
    :class:`_readalong.ReadAlongMismatch` rather than returning a page whose
    highlight is off by one -- a read-along that points at the wrong line is
    worse than a page with no audio at all.

    The pieces are the ones ``readalong.py`` uses on a page this project did
    not render; only the assembly differs, because here the document does not
    exist yet.
    """
    found = _readalong.narration_sources(narration_dir, src.stem)
    if found is None:
        return body_html, ""
    audio, cues = found
    label = _readalong.player_label(lang)

    wrapped = _readalong.wrap_sentences(
        body_html,
        _readalong.parse_vtt(cues.read_text(encoding="utf-8")),
        split=_narrate.split_sentences,
        opening=_narrate.quote_words(lang)[0],
        closing=_narrate.quote_words(lang)[1],
    )
    _readalong.copy_assets(out_dir)

    # One read, one measurement, two presentations: a clock in the player and
    # whole minutes in the caption. Read twice, as this did, they could not
    # disagree -- but the file was opened three times to build one block.
    spoken = _readalong.spoken_seconds(cues.read_text(encoding="utf-8"))
    meta = _readalong.listening_meta_html(spoken_seconds=spoken, lang=lang)
    player = _readalong.player_html(
        audio_src=_readalong.href_from(audio, out_dir),
        vtt_src=_readalong.href_from(cues, out_dir),
        label=label,
        lang=lang,
        duration_seconds=spoken,
        meta_html=meta,
        # A rendered page has no stylesheet of its own yet -- the site's
        # arrives at template time -- so only the body's own declarations
        # are readable here.
        colours=_readalong.player_colours(_readalong.page_palette(body_html)),
    )
    return f"{player}\n{wrapped}", _readalong.head_markup()


#: Languages written right to left (BCP-47 primary subtags). A page in one of
#: them without ``dir="rtl"`` lays its punctuation, lists and table columns
#: out backwards; ``lang`` alone does not set the direction.
RTL_LANGUAGES: frozenset[str] = frozenset(
    {
        "ar",
        "arc",
        "ckb",
        "dv",
        "fa",
        "he",
        "iw",
        "ks",
        "ku-arab",
        "pa-arab",
        "ps",
        "sd",
        "ug",
        "ur",
        "yi",
    }
)


def text_direction(lang: str) -> str:
    """``"rtl"`` for a right-to-left language tag, ``"ltr"`` otherwise."""
    tag = lang.strip().lower().replace("_", "-")
    if tag in RTL_LANGUAGES or tag.split("-")[0] in RTL_LANGUAGES:
        return "rtl"
    return "ltr"


#: An ``href`` the Markdown library wrote, captured in three parts.
_HREF_RE: re.Pattern[str] = re.compile(r'(<a\b[^>]*?\shref=")([^"]*)(")', re.I)


def _md_links_to_html(body_html: str) -> str:
    """
    Point relative links to Markdown sources at the pages built from them.

    ``[the guide](guide.md#install)`` is right in the editor and in the
    repository, and broken on the site this tool emits, where ``guide.md``
    became ``guide.html``. Absolute URLs, ``mailto:`` and the like, and
    in-page anchors are left alone.
    """

    def _fix(m: re.Match[str]) -> str:
        href = m.group(2)
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", href) or href.startswith(("//", "#")):
            return m.group(0)
        cut = len(re.match(r"[^?#]*", href).group(0))  # type: ignore[union-attr]
        path, tail = href[:cut], href[cut:]
        lower = path.lower()
        for suffix in (".markdown", ".md"):
            if lower.endswith(suffix):
                path = path[: -len(suffix)] + ".html"
                break
        return f"{m.group(1)}{path}{tail}{m.group(3)}"

    return _HREF_RE.sub(_fix, body_html)


def convert_one(
    src: Path,
    out_dir: Path,
    *,
    title: str = "",
    site_name: str = "",
    lang: str = "auto",
    description: str = "",
    katex_base: str = KATEX_CDN_BASE,
    narration_dir: Path | None = None,
) -> Conversion:
    """Convert a single Markdown file to a styled standalone HTML page."""
    try:
        import markdown  # type: ignore
    except ImportError:
        return Conversion(
            src,
            out_dir / f"{src.stem}.html",
            False,
            "missing dependency: markdown is a base dependency, so this install is broken: "
            "`pip install --force-reinstall sprezzature-publish`",
        )

    dst = out_dir / f"{src.stem}.html"
    try:
        source = read_source(src)
    except UnicodeDecodeError as exc:
        # One file saved in Latin-1 used to stop the whole build with a
        # traceback, leaving every page after it unconverted.
        return Conversion(
            src, dst, False, f"not UTF-8, skipped (byte {exc.start}): re-save it as UTF-8"
        )
    except OSError as exc:
        return Conversion(src, dst, False, f"unreadable: {exc.strerror or exc}")
    if "\0" in source:
        # Plain English in UTF-16 is valid UTF-8 with a NUL after each letter.
        return Conversion(src, dst, False, "not text, skipped (NUL bytes): re-save it as UTF-8")
    out_dir.mkdir(parents=True, exist_ok=True)
    # Frontmatter is metadata for the tool that reads the file, not prose for
    # the reader. The Markdown library has no notion of it and renders it as
    # a paragraph, so a converted SKILL.md opened with "name:
    # sprezzature-publish description: >- Turn a folder of Markdown…" before
    # its own title. The narration has always dropped it. Its ``title:`` and
    # ``description:`` are what the author wrote for the head, so they win.
    _meta, raw = split_frontmatter(source)
    # Language: detect from the document rather than assuming English, matching
    # the rest of the project (sprezzature-accessibility / sprezzature-audio detect, never default
    # silently). ``--lang auto`` (the default) triggers detection per file.
    if lang in ("", "auto"):
        lang = detect_text_language(raw)
    md = markdown.Markdown(
        extensions=["extra", "toc", "tables", "fenced_code", "sane_lists"],
        output_format="html5",
    )
    # Each local image gets its size (no layout shift), lazy loading past the
    # first, a 2x twin when one sits beside it, plus a blurred placeholder.
    body_html = _pixels.dress_images(_md_links_to_html(md.convert(raw)), src.parent)
    # Title and description as plain words: a heading inside a code fence is
    # not a heading, and a crawler should not read Markdown's asterisks.
    if title == "":
        title = markdown_title(source) or src.stem
    if description == "":
        description = markdown_summary(source)

    readalong_head = ""
    if narration_dir is not None:
        try:
            body_html, readalong_head = _attach_readalong(
                body_html,
                src=src,
                out_dir=out_dir,
                narration_dir=narration_dir,
                lang=lang,
            )
        except _readalong.ReadAlongMismatch as mismatch:
            return Conversion(
                src, out_dir / f"{src.stem}.html", False, f"read-along refused: {mismatch}"
            )

    page = PAGE_TEMPLATE.format(
        lang=html.escape(lang),
        direction=text_direction(lang),
        title=html.escape(title),
        description=html.escape(description),
        site_name=html.escape(site_name or title),
        katex_base=html.escape(katex_base),
        readalong_head=readalong_head,
        body=body_html,
    )
    dst.write_text(page, encoding="utf-8")
    mermaid = sum(1 for _line, info, _body in fenced_blocks(raw) if is_mermaid_fence(info))
    notes = [f"{mermaid} Mermaid left as code: {MERMAID_ADVICE}"] if mermaid else []
    if missing := _pixels.images_left_behind(body_html, out_dir):
        notes.append(f"images to copy beside the page: {', '.join(missing)}")
    return Conversion(src, dst, True, f"ok ({'; '.join(notes)})" if notes else "ok")


#: Folders under a source tree that hold somebody else's Markdown, never pages
#: of this site: a ``docs/`` with a virtual environment or a ``node_modules``
#: inside it put every dependency's README on the site.
SKIPPED_DIRS: frozenset[str] = frozenset({"node_modules", "__pycache__", "site-packages"})


def gather_inputs(target: Path) -> list[Path]:
    """
    Return the Markdown files to convert (the file, or all ``*.md`` under a dir).

    Under a directory, hidden folders (``.git``, ``.venv``) and the folders in
    :data:`SKIPPED_DIRS` are not walked.
    """
    if target.is_file():
        return [target]

    def _kept(p: Path) -> bool:
        parts = p.relative_to(target).parts[:-1]
        return p.is_file() and not any(
            part.startswith(".") or part in SKIPPED_DIRS for part in parts
        )

    found = [*target.rglob("*.md"), *target.rglob("*.markdown")]
    return sorted(p for p in found if _kept(p))


@sprezzature_command(
    "sprezzature-publish-html",
    help="Markdown → HTML converter integrated with the sprezzature skill — "
    "KaTeX for LaTeX, Tailwind shell.",
    epilog="\b\n"
    "Examples:\n"
    "  sprezzature-publish-html README.md --out site/\n"
    "  sprezzature-publish-html docs/ --out site/ --title 'Docs' --lang en\n",
)
@click.argument("target", type=click.Path(path_type=Path))
@click.option("--out", type=click.Path(path_type=Path), required=True, help="Output directory.")
@click.option("--title", default="", help="Page title. Default: first H1 of each source.")
@click.option(
    "--site-name",
    "site_name",
    default="",
    help="Sticky-header brand name. Default: page title.",
)
@click.option(
    "--lang",
    default="auto",
    help="HTML lang attribute (BCP-47). Default: auto = detect per file.",
)
@click.option(
    "--description",
    default="",
    help="Meta description. Default: first prose paragraph (truncated).",
)
@click.option(
    "--katex-base",
    "katex_base",
    default=KATEX_CDN_BASE,
    help="Base URL for KaTeX assets. Pass a local path for an offline build. "
    "Default: jsdelivr CDN.",
)
@click.option(
    "--readalong",
    "narration_dir",
    type=click.Path(path_type=Path),
    default=None,
    help="Directory holding a narration run (the audio plus narration.vtt). "
    "Pages with a recording there get a player and a sentence-by-sentence "
    "highlight; pages without one are converted unchanged.",
)
def _cli(**options: Any) -> int:
    """Click command body: the flags arrive as keywords, the work is :func:`_run`."""
    return _run(SimpleNamespace(**options))


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for the Markdown-to-HTML converter; returns a process exit code."""
    return guard(lambda: run_command(_cli, argv), as_json=False)


def _run(args: SimpleNamespace) -> int:
    """Convert every Markdown source the parsed flags name; return the exit code."""

    inputs = gather_inputs(args.target)
    if not inputs:
        print(f"sprezzature-md-to-html: no Markdown files under {args.target}", file=sys.stderr)
        return 2

    # Mirror the input tree into the output so two sources with the same
    # basename in different directories do NOT overwrite each other
    # (e.g. api/index.md and guide/index.md → api/index.html, guide/index.html).
    # The root is the directory the user pointed at (or a single file's parent).
    root = args.target if args.target.is_dir() else args.target.parent

    failures = 0
    for src in inputs:
        # Relative to the tree as walked, not as resolved: a symlink to a file
        # elsewhere is still a page of this tree, and resolving it first made
        # ``relative_to`` raise and stop the build.
        rel_dir = src.relative_to(root).parent
        out_subdir = args.out / rel_dir
        result = convert_one(
            src,
            out_subdir,
            title=args.title,
            site_name=args.site_name,
            lang=args.lang,
            description=args.description,
            katex_base=args.katex_base.rstrip("/") + "/",
            narration_dir=args.narration_dir,
        )
        print(f"{result.src} → {result.dst}: {result.message}")
        if not result.ok:
            failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
