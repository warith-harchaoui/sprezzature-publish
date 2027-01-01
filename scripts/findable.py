#!/usr/bin/env python3
"""
findable
========

One report for search, generative and answer engines, ordered by what the
site is for.

The three disciplines share their foundations. Google says it outright:
"the same foundations of good SEO apply to generative AI search", and the
levers overlap — crawlable visible text, an answer before the detail, facts
with their source, a page that may be shown with a snippet. So this is one
run, not three tools: the site is read once (every format, through
:mod:`_content`), the declared calls to action are read once
(``ctas.yaml``, from :mod:`cta`), and every finding is tagged with **each**
goal it serves.

Ordered by the CTAs, not by goal
--------------------------------
The declared CTAs define the *money pages*: the pages that carry one, and
the page a CTA lands on. Their findings come first, and some rules are
errors there and nothing elsewhere: a blog post may be ``noindex``; the
pricing page may not. A page that carries a CTA and is ``noindex`` on
purpose (the thank-you page after a payment) is not a money page; a CTA's
landing page always is.

Pages declared ``unpublished`` in ``ctas.yaml`` (in the folder, not
online) are skipped by every rule, the sitemap check included.

What it runs
------------
* the existing head and index rules of :mod:`audit_site` (``SITE…``);
* the CTA audit of :mod:`cta` (``CTA…``) and the FAQ audit of :mod:`faq`
  (``FAQ…``);
* the rules below, which only make sense once the CTAs are known.

``FIND001`` (warning; error on a money page) — ``nosnippet`` or
``max-snippet:0``. Google: a page must be "eligible to be shown in Google
Search with a snippet" to appear in its AI features.
``FIND002`` (error) — a CTA's landing page is ``noindex``.
``FIND003`` (error) — a money page is missing from ``sitemap.xml``.
``FIND004`` (error) — a money page's canonical points at another page.
``FIND005`` (warning) — a money page has no FAQ.
``FIND006`` (info) — a money page states no number, quotation or cited
source, or states figures and links no source. GEO only: AGGARWAL et al.
(KDD 2024) measured these three as the levers that raise visibility in
generative answers; the report counts each one (:mod:`_geo_levers`). Never
an error.
``FIND007`` (warning) — a page names the offer and links to no money page.
``FIND008`` (info) — ``llms.txt`` does not carry the primary CTA.
``FIND009`` (warning) — the organisation is named differently across pages.
``FIND010`` (warning) — another action of a money page's body looks heavier
than the primary CTA (:mod:`_cta_look`).
``FIND011`` (warning) — a declared CTA's label names no action, or opens on
filler (:mod:`_cta_look`).

``--fix`` writes what the parts already fix deterministically — head tags,
``robots.txt`` and ``sitemap.xml`` (with ``--base-url``), FAQ markup — and
nothing a person has to write. A URL is read, never written.

Exit code
---------
* 0 — no errors.
* 1 — at least one error.
* 2 — nothing to read, or a URL that could not be fetched: one ``Error:``
  line on stderr.

``--json`` prints one envelope, ``{"ok": true, "data": {"declared",
"money_pages", "findings", "levers"}, "error": null}``.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import re
import sys
import urllib.parse
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import click

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cta_look  # noqa: E402
import audit_site as au  # noqa: E402
import faq  # noqa: E402
from _click import FormatChoice, run_command, sprezzature_command  # noqa: E402
from _content import PageContent, read_site, read_text  # noqa: E402
from _geo_levers import Levers, read_levers  # noqa: E402
from audit_site import ERROR, INFO, WARNING, Finding  # noqa: E402
from cta import (  # noqa: E402
    CtaPlan,
    audit_ctas,
    load_ctas,
    money_pages,
    normalize,
    partials,
    site_hosts,
)
from os_helper.envelope import emit  # noqa: E402

from sprezzature_publish._contract import guard, wants_json  # noqa: E402

SEO, GEO, AEO = "seo", "geo", "aeo"
ALL: tuple[str, ...] = (SEO, GEO, AEO)

#: Which goals each existing rule serves. A rule missing here is SEO.
GOALS: dict[str, tuple[str, ...]] = {
    "SITE000": ALL,
    "SITE001": ALL,
    "SITE002": ALL,
    "SITE003": (SEO, AEO),
    "SITE004": (SEO,),
    "SITE006": ALL,
    "SITE011": (SEO,),
    "SITE016": (GEO,),
    "SITE100": ALL,
    "SITE101": (SEO,),
    "SITE102": ALL,
    "SITE103": ALL,
    "SITE105": (GEO,),
    "CTA000": ALL,
    "CTA001": ALL,
    "CTA002": ALL,
    "FAQ001": (AEO, GEO),
    "FAQ002": (AEO,),
    "FAQ003": (AEO,),
    "FAQ004": (AEO,),
    "FIND001": ALL,
    "FIND002": ALL,
    "FIND003": (SEO, GEO),
    "FIND004": ALL,
    "FIND005": (AEO,),
    "FIND006": (GEO,),
    "FIND007": (SEO,),
    "FIND008": (GEO,),
    "FIND009": (GEO, AEO),
    # How the CTA looks decides whether the reader an engine sent acts on it.
    "FIND010": ALL,
    "FIND011": ALL,
}


@dataclass
class Tagged:
    """A finding, the goals it serves, and whether it is on a money page."""

    finding: Finding
    goals: tuple[str, ...]
    money: bool = False

    def as_dict(self) -> dict[str, object]:
        f = self.finding
        return {
            "path": f.path,
            "line": f.line,
            "rule": f.rule,
            "severity": f.severity,
            "message": f.message,
            "remedy": f.remedy,
            "goals": list(self.goals),
            "money_page": self.money,
        }


@dataclass
class Report:
    """The joint report: declared CTAs, money pages, findings in order."""

    declared: bool
    money_pages: list[str]
    findings: list[Tagged] = field(default_factory=list)
    levers: dict[str, Levers] = field(default_factory=dict)  # money page → what it offers to quote

    @property
    def errors(self) -> int:
        return sum(t.finding.severity == ERROR for t in self.findings)


# ── The rules that need the CTAs ───────────────────────────────────────────


def _page_url(path: str, prefix: str = "") -> str:
    """``fr/index.html`` → ``/fr``, ``a/b.html`` → ``/a/b.html``.

    ``prefix`` is the path the site is served under (``/docs`` for a site at
    ``https://example.org/docs/``), which the sitemap and the canonicals
    spell and the folder on disk does not.
    """
    return normalize(prefix + "/" + path)


def _site_prefix(base_url: str, sitemap: set[str] | None) -> str:
    """The path a site is served under: from ``base_url``, else from its sitemap.

    Without a base URL, a sitemap whose every address sits under one
    directory says where the site lives, provided it lists that directory's
    home and at least one page below it. Anything less certain answers
    ``""``, the host root.
    """
    if base_url:
        return urllib.parse.urlsplit(base_url).path.rstrip("/")
    if not sitemap:
        return ""
    first = {path.split("/")[1] for path in sitemap}
    if len(first) != 1 or "" in first:
        return ""
    prefix = "/" + first.pop()
    under = [path for path in sitemap if path.startswith(prefix + "/")]
    return prefix if prefix in sitemap and under else ""


def _sitemap_paths(root: Path) -> set[str] | None:
    sitemap = root / "sitemap.xml"
    if not sitemap.is_file():
        return None
    locs = au._sitemap_locs(sitemap.read_text(encoding="utf-8", errors="replace"))
    return {normalize(urllib.parse.urlsplit(loc).path or "/") for loc in locs}


def _robots_tokens(page: PageContent) -> set[str]:
    return {t.strip() for t in re.split(r"[,\s]+", page.robots) if t.strip()}


def _lever_advice(page: PageContent, plan: CtaPlan | None) -> str:
    """What a money page lacks for a generative engine to quote it, or ``""``."""
    levers = read_levers(page, plan)
    if levers.numbers and not levers.sources:
        return (
            f"{levers.numbers} number{'' if levers.numbers == 1 else 's'} and no cited source on "
            "this money page. Link the source of any figure that comes from elsewhere: a reader "
            "checks it there, and cited sources raise visibility in generative answers "
            "(AGGARWAL et al., KDD 2024)."
        )
    if levers.quotations or levers.sources or faq.numbers(page.text):
        return ""
    return (
        "No number, quotation or cited source on this money page. Generative "
        "engines cite pages with facts (AGGARWAL et al., KDD 2024)."
    )


def cta_rules(
    pages: list[PageContent],
    plan: CtaPlan | None,
    money: list[str],
    root: Path | None,
    base_url: str = "",
) -> list[Finding]:
    """``FIND001`` to ``FIND009``: the findability of what the site is for."""
    out: list[Finding] = []
    money_set = set(money)
    shell = partials(pages)
    sitemap = _sitemap_paths(root) if root is not None else None
    prefix = _site_prefix(base_url, sitemap)

    for page in pages:
        if not page.is_page or page.path in shell:
            continue
        tokens = _robots_tokens(page)
        is_money = page.path in money_set
        if "nosnippet" in tokens or "max-snippet:0" in tokens:
            out.append(
                Finding(
                    page.path,
                    0,
                    "FIND001",
                    ERROR if is_money else WARNING,
                    "robots meta forbids a snippet ("
                    + ", ".join(sorted(tokens & {"nosnippet", "max-snippet:0"}))
                    + "); Google shows in its AI features only pages eligible for one.",
                    "remove it unless hiding the text is the point",
                )
            )
        if not is_money:
            continue
        if "noindex" in tokens or "none" in tokens:
            out.append(
                Finding(
                    page.path,
                    0,
                    "FIND002",
                    ERROR,
                    "A call to action lands on this page and it is noindex: "
                    "no engine will show it.",
                    "remove noindex from this page",
                )
            )
        if sitemap is not None and _page_url(page.path, prefix) not in sitemap:
            out.append(
                Finding(
                    page.path,
                    0,
                    "FIND003",
                    ERROR,
                    "A money page is missing from sitemap.xml.",
                    "--fix --base-url https://… regenerates it",
                )
            )
        if page.canonical:
            target = normalize(urllib.parse.urlsplit(page.canonical).path or "/")
            own = _page_url(page.path, prefix)
            if target not in {own, own.removesuffix(".html")}:
                out.append(
                    Finding(
                        page.path,
                        0,
                        "FIND004",
                        ERROR,
                        f"A money page names another page as canonical ({page.canonical}).",
                        "point the canonical at this page",
                    )
                )
        if not page.faq:
            out.append(
                Finding(
                    page.path,
                    page.main_end_line,
                    "FIND005",
                    WARNING,
                    "A money page has no FAQ: the questions between a reader and the CTA "
                    "go unanswered here, and answer engines find nothing to quote.",
                    "sprezzature-publish-faq <site>",
                )
            )
        if advice := _lever_advice(page, plan):
            out.append(Finding(page.path, 0, "FIND006", INFO, advice, ""))

    if plan and plan.organization and money_set:
        name = plan.organization.lower()
        # A link is spelled from the folder (``/b.html``) when relative and
        # from the host (``/docs/b.html``) when absolute: both reach the page.
        spelled = {_page_url(m) for m in money_set} | {_page_url(m, prefix) for m in money_set}
        targets = spelled | {url.removesuffix(".html") for url in spelled}
        hosts = site_hosts(pages)
        for page in pages:
            if not page.is_page or page.path in shell or page.path in money_set:
                continue
            if page.text.lower().count(name) < 2:
                continue
            links = {normalize(a.href, page.path, hosts) for a in page.actionables if a.href}
            if not links & targets:
                out.append(
                    Finding(
                        page.path,
                        0,
                        "FIND007",
                        WARNING,
                        f"This page names {plan.organization} and links to no money page.",
                        f"link {sorted(money_set)[0]} with words that say what it is",
                    )
                )

    primary = plan.primary if plan else None
    llms = root / "llms.txt" if root is not None else None
    if primary and llms is not None and llms.is_file():
        body = llms.read_text(encoding="utf-8", errors="replace")
        if primary.url not in body and normalize(primary.url) not in body:
            out.append(
                Finding(
                    "llms.txt",
                    0,
                    "FIND008",
                    INFO,
                    f"llms.txt does not carry the primary CTA ({primary.url}); an agent "
                    "acting for a reader cannot hand it over.",
                    f"sprezzature-publish-indexes … --cta '{primary.label}={primary.url}'",
                )
            )

    names = Counter(
        page.jsonld_names[t]
        for page in pages
        for t in ("Organization", "Corporation", "LocalBusiness")
        if page.jsonld_names.get(t)
    )
    if plan and plan.organization:
        names.update([plan.organization])
    if len(names) > 1:
        out.append(
            Finding(
                "",
                0,
                "FIND009",
                WARNING,
                "The organisation is named "
                + " / ".join(f"'{n}'" for n, _ in names.most_common(4))
                + "; engines attach answers to one name.",
                "use one name everywhere, the one in ctas.yaml",
            )
        )
    return out


# ── The joint run ──────────────────────────────────────────────────────────


def _html_findings(root: Path, *, base_url: str, plan: CtaPlan | None = None) -> list[Finding]:
    html_pages = au.gather_pages(root)
    out: list[Finding] = []
    if not html_pages:
        return out
    base = au.site_root(root, html_pages)
    skip = plan.is_unpublished if plan else None
    for path in html_pages:
        try:
            where = path.relative_to(base).as_posix()
        except ValueError:
            where = path.name
        if skip and skip(where):
            continue
        facts = au.scan_page(path.read_text(encoding="utf-8", errors="replace"))
        out.extend(au.audit_page(where, facts, have_base_url=bool(base_url)))
    out.extend(au.as_findings(au.speed.audit_linked_font_faces(html_pages, base)))
    for f in au.audit_indexes(base, base_url, skip=skip):
        out.append(f)
    return out


def findable(
    pages: list[PageContent],
    plan: CtaPlan | None,
    *,
    root: Path | None = None,
    base_url: str = "",
    head_findings: list[Finding] | None = None,
) -> Report:
    """Run every rule on one reading of the site and order the result.

    Parameters
    ----------
    pages : list of PageContent
        The site, read once.
    plan : CtaPlan or None
        The declared CTAs; ``None`` is reported (``CTA000``), not guessed.
    root : Path, optional
        The site folder, for the index files. ``None`` for pages sent over
        HTTP, which have no folder.
    base_url : str
        The public origin, when known.
    head_findings : list of Finding, optional
        The ``SITE…`` findings, when the caller already has them; computed
        from ``root`` otherwise.

    Returns
    -------
    Report
        Money pages first, then errors before warnings before advice.
    """
    if plan is not None:
        pages = plan.published(pages)
    money = money_pages(pages, plan) if plan and plan.ctas else []
    raw: list[Finding] = []
    if head_findings is not None:
        raw += [f for f in head_findings if not (plan and f.path and plan.is_unpublished(f.path))]
    elif root is not None:
        raw += _html_findings(root, base_url=base_url, plan=plan)
    raw += audit_ctas(pages, plan or CtaPlan())
    raw += faq.audit_faq(pages, organization=plan.organization if plan else "")
    raw += cta_rules(pages, plan, money, root, base_url)
    raw += _cta_look.look_rules(pages, plan, money)

    money_set = set(money)
    tagged = [
        Tagged(f, GOALS.get(f.rule, (SEO,)), f.path in money_set or f.path.endswith(tuple(money)))
        for f in raw
    ]
    rank = {ERROR: 0, WARNING: 1, INFO: 2}
    tagged.sort(
        key=lambda t: (not t.money, rank.get(t.finding.severity, 3), t.finding.rule, t.finding.path)
    )
    levers = {page.path: read_levers(page, plan) for page in pages if page.path in money_set}
    return Report(
        declared=bool(plan and plan.ctas), money_pages=money, findings=tagged, levers=levers
    )


def render_text(report: Report, per_rule: int = 6) -> str:
    """The report as text: money pages first, at most ``per_rule`` lines a rule."""
    lines = []
    if report.money_pages:
        lines.append("Money pages: " + ", ".join(report.money_pages[:8]))
    else:
        lines.append(
            "No money pages: declare the CTAs first (sprezzature-publish-cta), "
            "so the report knows what the site is for."
        )
    if report.levers:
        lines.append("\nWhat a generative engine can quote (AGGARWAL et al., KDD 2024):")
        lines += [f"  {path}: {levers.line()}" for path, levers in list(report.levers.items())[:8]]
    shown: Counter[str] = Counter()
    total = Counter(t.finding.rule for t in report.findings)
    section = None
    for t in report.findings:
        head = "On money pages" if t.money else "Elsewhere"
        if head != section:
            section = head
            lines.append(f"\n{head}:")
        f = t.finding
        shown[f.rule] += 1
        if shown[f.rule] > per_rule:
            continue
        where = f"{f.path}:{f.line}" if f.line else (f.path or "site")
        lines.append(f"{where}: {f.severity}: {f.rule} [{'+'.join(t.goals)}]: {f.message}")
        if f.remedy:
            lines.append(f"    → {f.remedy}")
        if shown[f.rule] == per_rule and total[f.rule] > per_rule:
            lines.append(f"    … and {total[f.rule] - per_rule} more {f.rule} (--json)")
    goals = Counter(g for t in report.findings for g in t.goals)
    lines.append(
        f"\n{len(report.findings)} finding(s), {report.errors} error(s); "
        + ", ".join(f"{g.upper()} {goals[g]}" for g in ALL)
    )
    return "\n".join(lines)


def fix_site(root: Path, *, base_url: str, lang: str) -> list[str]:
    """Apply every deterministic repair the parts already know. Returns paths."""
    written: list[str] = []
    html_pages = au.gather_pages(root)
    base = au.site_root(root, html_pages) if html_pages else root
    for path in html_pages:
        maybe = au.read_for_fix(path)
        if maybe is None:
            continue
        text = maybe
        facts = au.scan_page(text)
        try:
            rel = path.relative_to(base)
        except ValueError:
            rel = Path(path.name)
        insertions = au.plan_insertions(
            facts, root=base, page_rel=rel, base_url=base_url, theme_color="", og_image=""
        )
        new = au.apply_fix(text, facts, insertions, lang)
        if new != text:
            path.write_text(new, encoding="utf-8")
            written.append(rel.as_posix())
    if base_url:
        written += [p.name for p in au._fix_indexes(base, base_url, dry_run=False)]
    written += faq.fix_faq(read_site(root), root)
    return written


# ── CLI ────────────────────────────────────────────────────────────────────


@sprezzature_command(
    "sprezzature-publish-findable",
    help=(
        "One report for search, generative and answer engines (SEO, GEO, AEO), "
        "ordered by the site's declared calls to action: money pages first, each "
        "finding tagged with every goal it serves. --fix applies the "
        "deterministic repairs; a URL is only ever read."
    ),
    epilog=(
        "Examples:\n\n"
        "\b\n"
        "  sprezzature-publish-findable site/\n"
        "  sprezzature-publish-findable site/ --ctas ctas.yaml --base-url https://example.org --fix\n"
        "  sprezzature-publish-findable https://example.org/pricing\n"
        "  sprezzature-publish-findable site/ --json\n"
    ),
)
@click.argument("target")
@click.option(
    "--ctas",
    "ctas_path",
    type=click.Path(path_type=Path),
    default=None,
    help="The declared CTAs. Default: ctas.yaml in the site folder, when present.",
)
@click.option("--base-url", default="", help="The site's public origin, e.g. https://example.org.")
@click.option("--lang", default="", help="With --fix: the lang attribute to add where missing.")
@click.option("--fix", is_flag=True, help="Apply the deterministic repairs, then report.")
@click.option("--json", "as_json", is_flag=True, help="Print the result as one JSON envelope.")
@click.option(
    "--format",
    "fmt",
    type=FormatChoice(["text"]),
    default="text",
    hidden=True,
    help="Kept for `--format text`; JSON is --json.",
)
def cli(
    target: str,
    ctas_path: Path | None,
    base_url: str,
    lang: str,
    fix: bool,
    as_json: bool,
    fmt: str,
) -> int:
    """Report what stands between the site and the engines, CTA first."""
    del fmt  # text is the only shape --format still names
    if au.is_url(target):
        if fix:
            raise ValueError("--fix cannot write to a URL.")
        status, body = au.fetch(target)
        if status != 200 or not body:
            raise OSError(f"could not fetch {target}")
        path = urllib.parse.urlsplit(target).path.lstrip("/") or "index.html"
        page = read_text(body, path if "." in Path(path).name else path + "/index.html", "html")
        plan = load_ctas(ctas_path) if ctas_path and ctas_path.is_file() else None
        parsed = urllib.parse.urlsplit(target)
        heads = au.audit_page(target, au.scan_page(body), have_base_url=True)
        heads += au.audit_remote_indexes(f"{parsed.scheme}://{parsed.netloc}")
        report = findable([page] if page else [], plan, head_findings=heads)
    else:
        root = Path(target)
        if not root.exists():
            raise FileNotFoundError(f"no such path: {root}")
        site = root if root.is_dir() else root.parent
        if fix:
            for p in fix_site(site, base_url=base_url, lang=lang):
                click.echo(f"→ repaired {p}", err=True)
        pages = read_site(root)
        if not pages:
            raise ValueError(f"nothing to read under {root}")
        ctas_file = ctas_path or (site / "ctas.yaml")
        plan = load_ctas(ctas_file) if ctas_file.is_file() else None
        report = findable(pages, plan, root=site, base_url=base_url)

    if as_json:
        emit(
            {
                "declared": report.declared,
                "money_pages": report.money_pages,
                "findings": [t.as_dict() for t in report.findings],
                "levers": {path: levers.as_dict() for path, levers in report.levers.items()},
            }
        )
    else:
        click.echo(render_text(report))
    return 1 if report.errors else 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; returns a process exit code (2 when the audit cannot run)."""
    return guard(lambda: run_command(cli, argv), as_json=wants_json(argv), failure_exit=2)


if __name__ == "__main__":
    raise SystemExit(main())
