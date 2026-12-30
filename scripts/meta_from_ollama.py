#!/usr/bin/env python3
"""
meta_from_ollama
================

Draft HTML ``<meta>`` tags from a page's *goal and content*, using a local
model on an OpenAI-compatible server. The tool reads either a free-text goal description, an existing
HTML file, or a live URL, alone or in combination, and returns a single
JSON object with suggested values for the canonical web meta surfaces.

The script does NOT write to your HTML. It prints the suggestions to stdout;
the author reviews and pastes (or pipes into a build step).

Output schema
-------------
Every successful run prints one envelope, ``{"ok": true, "data": <object>,
"error": null}``, whose ``data`` holds these keys (string unless otherwise
noted):

* ``title`` — page title, ≤ 60 chars, topic first, brand last separated by " — ".
* ``description`` — meta description, 120–155 chars, one factual sentence.
* ``og_title`` — Open Graph title, usually the topic part of ``title``.
* ``og_description`` — Open Graph description, mirrors ``description``.
* ``og_image_alt`` — short alt for the hero image. ``""`` if no hero known.
* ``twitter_title``, ``twitter_description`` — mirror the og fields.
* ``schema_type`` — Schema.org ``@type`` for JSON-LD (``WebSite``, ``Article``, …).
* ``keywords_hint`` — array of 3–8 short keywords for the author's reference.
  *Not* meant to be emitted as ``<meta name="keywords">`` (a deprecated tag).
* ``canonical`` — included only when ``--canonical`` was passed.

Usage
-----
::

    # From a goal description only
    python meta_from_ollama.py --goal "Marketing landing for product X" \\
                               --site-name "Acme"

    # From a local HTML file
    python meta_from_ollama.py path/to/page.html --site-name "Acme"

    # From a live URL, in French, pinned to a canonical URL
    python meta_from_ollama.py https://example.com/about \\
                               --lang fr --canonical https://example.com/about

    # Bypass the on-disk cache for this single run
    python meta_from_ollama.py --goal "FAQ page" --no-cache

Standards
---------
The keys mirror the union of W3C HTML / WHATWG HTML Living Standard,
Open Graph (`ogp.me`_), Twitter Cards, Schema.org and Google Search
Central guidance. See ``sprezzature/references/meta-tags.md``.

.. _ogp.me: https://ogp.me/

Notes
-----
* Requires Python 3.10+, ``best-engine-ai-helper``. No Pillow dependency.
* Model and server come from best-engine-ai-helper (``BEST_LLM_BASE_URL``,
  ``BEST_LLM_TEXT``); any OpenAI-compatible server will do.
* On-disk cache lives under ``~/.cache/sprezzature-skill/meta/`` by default.
  Override with ``SPREZZATURE_CACHE_DIR``; disable with ``SPREZZATURE_NO_CACHE=1`` or
  ``--no-cache``. It is a `wallet-helper`_ ledger (see :mod:`_wallet`), so two
  runs asking for the same page at the same moment make **one** model call and
  the second waits on the first, rather than both asking and disagreeing.

.. _wallet-helper: https://github.com/warith-harchaoui/wallet-helper

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path as _PathHelper

sys.path.insert(0, str(_PathHelper(__file__).resolve().parent))
from pathlib import Path

import click
import os_helper as osh
from _click import run_command, sprezzature_command  # noqa: E402
from os_helper.envelope import emit  # noqa: E402

from sprezzature_publish._contract import guard  # noqa: E402

# Every LLM/VLM call across sprezzature-* routes through this one function —
# no script imports a model client directly. The `engine=` built by
# `_server.server_engine` sends it, over the OpenAI wire format, to the server
# BEST_LLM_BASE_URL names; nothing more than /v1/chat/completions is required.
try:
    from best_engine_ai_helper.llm import chat as _llm_chat
except ImportError as _exc:  # pragma: no cover - dependency guard
    raise SystemExit(
        "this tool asks a local model through best-engine-ai-helper, a base dependency, so this install is broken: "
        "pip install 'sprezzature-publish'"
    ) from _exc

# The shared server helpers live in _server.py inside this skill folder so
# the script does not need a cross-skill import after the 0.2.0 split.
sys.path.insert(0, str(Path(__file__).parent))
from _lang import detect_text_language, extract_body_text  # noqa: E402
from _server import (  # noqa: E402
    LANG_INSTRUCTIONS,
    detect_lang,
    pick_default_model,
    server_engine,
    unreachable_hint,
)
from _wallet import memoized  # noqa: E402

# ── Module-level configuration ────────────────────────────────────────────────

#: Hard limit on the size of HTML text content forwarded to the model. Pages
#: longer than this are truncated; the meta-tag task does not benefit from
#: feeding the entire DOM.
PAGE_TEXT_LIMIT: int = 6000

#: Directory where successful JSON outputs are cached. Override with the
#: ``SPREZZATURE_CACHE_DIR`` env var.
CACHE_DIR: Path = (
    Path(
        os.environ.get("SPREZZATURE_CACHE_DIR")
        or os.environ.get("FRONT_CACHE_DIR")
        or Path.home() / ".cache" / "sprezzature-skill"
    )
    / "meta"
)

#: Cache toggle, mirroring the same flag in :mod:`alt_from_ollama`.
NO_CACHE: bool = bool(os.environ.get("SPREZZATURE_NO_CACHE") or os.environ.get("FRONT_NO_CACHE"))

#: Schema-of-output fragment appended to every prompt. Kept verbatim to give
#: the model an explicit contract — :func:`extract_json` also
#: enforces this at parse time, but the human-readable spec helps the model.
JSON_SCHEMA_HINT: str = """
Return a single JSON object, no prose around it, with exactly these keys:

  title              ≤ 60 chars, page-topic first, brand last separated by " — ".
  description        120–155 chars, one sentence, no marketing buzzwords.
  og_title           ≤ 60 chars. Usually identical to title (without brand).
  og_description     ≤ 155 chars. Usually identical to description.
  og_image_alt       Short description of the hero image content. ≤ 125 chars.
                     Empty string if no hero image is known.
  twitter_title      Same content as og_title.
  twitter_description Same content as og_description.
  schema_type        One of: WebSite, Article, NewsArticle, BlogPosting,
                     Product, Person, Recipe, Event,
                     LocalBusiness, Organization.
  keywords_hint      Array of 3–8 short keywords for the author's reference.
                     These are NOT meant to be emitted as <meta name="keywords">.

Rules:
  - No "Welcome to", no "Discover", no "Boost", no emojis.
  - Do not invent facts (numbers, names, claims).
  - If a value is unknown, return an empty string for it.
  - Output strict JSON — double-quoted keys and strings, no trailing comma.
"""


# ── Cache helpers ───────────────────────────────────────────────────────────


def _cache_key(goal: str, page_text: str, site_name: str, lang: str, model: str) -> str:
    """
    Compute a 32-character cache key from the inputs that affect the output.

    Parameters
    ----------
    goal : str
        Free-text goal description supplied via ``--goal``.
    page_text : str
        Text extracted from the source (HTML file or URL), or ``""``.
    site_name : str
        Brand / site name supplied via ``--site-name``.
    lang : str
        Two-letter language code.
    model : str
        Model id sent to the server.

    Returns
    -------
    str
        32 hex characters suitable as a filename stem.
    """
    # NUL separators avoid ambiguity when one input contains a delimiter.
    # SHA-256, not os-helper's BLAKE2b default: the memo is keyed on it.
    key = f"{goal}\x00{page_text}\x00{site_name}\x00{lang}\x00{model}"
    return osh.hash_string(key, size=32, algorithm="sha256")


# The read/write pair that used to live here is gone, and :func:`_cache_key`
# above is all that remains of it. The pair held two of the four properties a
# result cache can have — content addressing and survival across a restart —
# and missed the one that matters when a site is built by more than one
# process: three processes asking for the same rewrite on a cold cache made
# three real model calls 0.2 ms apart, got three *different* answers to one
# question, and the entry that survived was whichever happened to be written
# last. :mod:`_wallet` closes that gap; the key did not need replacing.


# ── Errors the memoized closure raises ──────────────────────────────────────
#
# The heavy call has to sit *inside* the closure for the single-flight to mean
# anything; a closure cannot `return 2`. These two carry the failures out
# of it. Both are RuntimeErrors, so each ends as one `Error:` line, a failed
# envelope and exit 1 (lot 7, 2026-12-28; an unreachable model was exit 2
# before). A failure in the cache layer itself is neither and propagates.


class _ModelUnreachable(RuntimeError):
    """The LLM backend could not be reached, or answered with an error."""


class _UnparseableAnswer(RuntimeError):
    """The model answered, but not with the JSON object the prompt asked for."""


# ── HTML fetching + cheap text extraction ───────────────────────────────────


def fetch_url(url: str) -> str:
    """
    Fetch an HTTP(S) URL and return the body as a string.

    Parameters
    ----------
    url : str
        Absolute ``http(s)://`` URL.

    Returns
    -------
    str
        Decoded response body, in the charset the server declares.

    Raises
    ------
    click.ClickException
        When the page cannot be fetched or answers with an error status.

    The fetch is :func:`audit_site.fetch`: a User-Agent, a timeout, a size
    cap and the declared charset. This one decoded every page as UTF-8 and
    dropped what did not fit ("Café crème" came back "Caf crme"), read the
    body whole, and ended a 404 in a traceback.
    """
    from audit_site import fetch

    status, body = fetch(url)
    if status != 200:
        reason = f"HTTP {status}" if status else "unreachable"
        raise click.ClickException(f"could not fetch {url} ({reason})")
    return body


def extract_text(html: str, limit: int = PAGE_TEXT_LIMIT) -> str:
    """
    Return the readable body text of an HTML page, truncated to ``limit``.

    Delegates to the shared :func:`_lang.extract_body_text` (the one canonical
    HTML→text extractor across the suite — drops ``<script>`` / ``<style>``,
    strips tags, collapses whitespace) and applies the meta-specific length cap.

    Parameters
    ----------
    html : str
        Raw HTML.
    limit : int, optional
        Truncate the extracted text at this many characters. Default
        :data:`PAGE_TEXT_LIMIT`.

    Returns
    -------
    str
        Whitespace-collapsed body text, truncated to ``limit``.
    """
    return extract_body_text(html, "html")[:limit]


# ── Prompt + JSON extraction ────────────────────────────────────────────────

# ── Prompt construction ─────────────────────────────────────────────────────
#
# The prompt body and JSON schema live in
# scripts/prompts/meta_tags_json.yaml. This function only assembles the
# dynamic prefix (language line + optional brand / goal / page blocks)
# before delegating to the loader.

# Deferred import — see plain_language.py for the same pattern.
try:
    from _prompts import render as render_prompt  # type: ignore

    HAVE_PROMPTS = True
except ImportError:
    HAVE_PROMPTS = False


def build_prompt(goal: str, page_text: str, site_name: str, lang: str) -> str:
    """
    Compose the prompt sent to the model.

    Parameters
    ----------
    goal : str
        Page goal as supplied by the caller.
    page_text : str
        Extracted page text (may be empty).
    site_name : str
        Brand / site name (may be empty).
    lang : str
        Target language code.

    Returns
    -------
    str
        Full prompt ready to send to the model.
    """
    lang_line: str = LANG_INSTRUCTIONS.get(lang, LANG_INSTRUCTIONS["en"])
    brand_block: str = f"\nBrand / site name: {site_name}\n" if site_name else ""
    goal_block: str = f"\nPage goal: {goal}\n" if goal else ""
    page_block: str = f"\nPage content (extracted text):\n{page_text}\n" if page_text else ""

    if not HAVE_PROMPTS:
        # Fallback when _prompts is not importable. Keeps a usable —
        # though minimal — prompt so the script does not hard-crash.
        return (
            f"{lang_line}\n{JSON_SCHEMA_HINT}"
            f"{brand_block}{goal_block}{page_block}\nWrite the JSON now."
        )

    return render_prompt(
        "meta_tags_json",
        prompts_dir=Path(__file__).resolve().parent / "prompts",
        lang_line=lang_line,
        brand_block=brand_block,
        goal_block=goal_block,
        page_block=page_block,
    )


def extract_json(text: str) -> dict:
    """
    Locate the first JSON object in a (possibly noisy) model reply.

    Some models still wrap their JSON in stray prose despite ``format=json``.
    The recovery is conservative — slice from the first ``{`` to the last
    ``}`` and try to parse what is between.

    Parameters
    ----------
    text : str
        Raw model output.

    Returns
    -------
    dict
        Parsed JSON object.

    Raises
    ------
    ValueError
        When no balanced braces are found.
    json.JSONDecodeError
        When the bracketed content is not valid JSON.
    """
    text = text.strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError(f"Model did not return JSON. Raw response:\n{text}")
    return json.loads(text[start : end + 1])


# ── CLI entry point ─────────────────────────────────────────────────────────


@sprezzature_command(
    "sprezzature-publish-meta",
    help=(
        "Draft per-page meta tags (title, description, Open Graph, Twitter "
        "Card, Schema.org @type) via a model on an OpenAI-compatible server. Returns a strict "
        "JSON object on stdout."
    ),
    epilog=(
        "Examples:\n"
        "  sprezzature-publish-meta page.html --site-name 'Acme'\n"
        "  sprezzature-publish-meta --goal 'Landing page for an ML lab' --lang en\n"
    ),
)
@click.argument("source", required=False, default=None)
@click.option(
    "--goal",
    default="",
    help="Free-text page goal.",
)
@click.option(
    "--site-name",
    "site_name",
    default="",
    help="Brand or site name.",
)
@click.option(
    "--canonical",
    default="",
    help="Canonical absolute URL. Echoed straight into the JSON output.",
)
@click.option(
    "--lang",
    default=None,
    help="BCP-47 base tag (en, fr, es, …).",
)
@click.option(
    "--no-cache",
    "no_cache",
    is_flag=True,
    default=False,
    help="Bypass the on-disk cache for this run.",
)
def _cli(
    source: str | None,
    goal: str,
    site_name: str,
    canonical: str,
    lang: str | None,
    no_cache: bool,
) -> int:
    """Click command body for ``meta_from_ollama``; returns an int exit code.

    Returns
    -------
    int
        Process exit code: ``0`` on success, ``1`` on a JSON parse failure,
        ``2`` when the model server cannot be reached.
    """
    # The cache flag is module-level; flipping it inside the command keeps
    # the control flow in this function instead of leaking into Click.
    if no_cache:
        global NO_CACHE
        NO_CACHE = True

    # Either a source or a goal must be present; otherwise the model has
    # nothing to work from. ``UsageError`` mirrors the prior argparse
    # ``parser.error`` path so ``main()`` still raises ``SystemExit(2)``.
    if not source and not goal:
        raise click.UsageError("Provide a source (HTML path or URL) or --goal.")

    # Pull the page text first so the cache key incorporates the actual content.
    page_text: str = ""
    if source:
        if re.match(r"^https?://", source, re.I):
            page_text = extract_text(fetch_url(source))
        else:
            page = Path(source)
            if not page.is_file():
                raise click.BadParameter(f"no such file: {source}", param_hint="SOURCE")
            page_text = extract_text(page.read_text(encoding="utf-8", errors="ignore"))

    # Language: explicit --lang wins. Otherwise ALWAYS detect from the
    # extracted page text via langdetect — no configured default; the
    # env/locale signal is only the no-text floor.
    if lang:
        resolved_lang: str = lang.lower()[:2]
    elif page_text:
        resolved_lang = detect_text_language(page_text, fallback=detect_lang())
    else:
        resolved_lang = detect_lang()
    # The model comes from the server's configuration, not a CLI knob.
    resolved_model: str = pick_default_model()

    cache_k = _cache_key(goal, page_text, site_name, resolved_lang, resolved_model)

    def ask_the_model() -> dict:
        """The whole expensive call, so the single-flight actually encloses it."""
        prompt = build_prompt(goal, page_text, site_name, resolved_lang)
        try:
            raw: str = str(
                _llm_chat(prompt, model=resolved_model, engine=server_engine(resolved_model))
            )
        except RuntimeError as exc:
            # best_engine_ai_helper.llm.chat wraps connection/HTTP failures into
            # RuntimeError (not requests.exceptions.*) regardless of backend.
            raise _ModelUnreachable(str(exc)) from exc
        try:
            return extract_json(raw)
        except Exception as exc:
            # The model failed to produce parseable JSON. Surface the raw output
            # so the user can debug the prompt instead of getting a cryptic trace.
            raise _UnparseableAnswer(str(exc)) from exc

    try:
        parsed: dict = memoized(
            "meta",
            cache_k,
            ask_the_model,
            cache_dir=CACHE_DIR,
            enabled=not NO_CACHE,
        )
    except _ModelUnreachable as exc:
        # One line plus the failed envelope: stdout is always JSON here.
        raise RuntimeError(unreachable_hint(resolved_model)) from exc

    # The canonical URL is *not* part of the cache key (it does not affect the
    # model's output), so it is layered on at print time — on a hit and on a
    # miss alike, which used to be two branches that had to agree.
    if canonical:
        parsed["canonical"] = canonical
    emit(parsed)
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Delegates to the Click command; see :func:`_cli`.

    The command always prints JSON: one envelope on success, a failed one
    (with one ``Error:`` line on stderr, exit 1) when the model cannot be
    reached or answers with something that is not JSON.
    """
    return guard(lambda: run_command(_cli, argv), as_json=True)


if __name__ == "__main__":
    sys.exit(main())
