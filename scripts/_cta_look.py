#!/usr/bin/env python3
"""
_cta_look
=========

How a declared call to action looks on the page that carries it. ``cta``
checks that the CTA is there; these rules check that a reader sees it as
the thing to do, and knows what it does before clicking.

``FIND010`` (warning) **The primary CTA is outranked.** On a page whose
body offers the primary CTA, another action of the body is heavier
(:func:`cta.style_weight`: filled over outlined over chip over text link).
NN/g gives the primary action the strongest emphasis; Baymard found 48 %
of e-commerce sites neglect at least one of unique primary styling,
prominence, placement, label (https://baymard.com/blog/button-design).
Only the body counts: a header button seen on every page is not the
page's own choice.
``FIND011`` (warning) **The CTA's label names no action.** The visible text
of a declared CTA is vague (``Learn more``, ``Submit``, ``En savoir plus``)
or opens on filler (``Click here to``, ``Découvrez``). A reader scanning a
page reads about two words of a line (Nielsen, 2009,
https://www.nngroup.com/articles/first-2-words-a-signal-for-scanning/);
the CTA is the line where those two words decide. WCAG 2.4.9 (level AAA,
failure F84) asks a link's text to say its purpose alone. The vocabulary is
the one of ``TELL010`` and ``TELL011`` in sprezzature-ui's
``audit_generic_tells``, restricted here to the declared CTAs of a money
page.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from _content import Actionable, PageContent
from audit_site import WARNING, Finding
from cta import CtaPlan, CtaSpec, is_utility, normalize, style_weight

#: The rule ids this module emits, in report order.
RULES: tuple[str, ...] = ("FIND010", "FIND011")

#: Landmarks every page of a site repeats; a CTA there is not the page's own.
_SHELL = frozenset({"header", "nav", "footer"})

#: Whole labels that name no action, English and French. Twin of
#: ``VAGUE_LABELS`` in sprezzature-ui's ``audit_generic_tells``.
VAGUE_LABELS: frozenset[str] = frozenset(
    {
        "submit",
        "click here",
        "click",
        "here",
        "learn more",
        "read more",
        "more",
        "more info",
        "details",
        "go",
        "send",
        "continue",
        "valider",
        "soumettre",
        "envoyer",
        "continuer",
        "cliquez ici",
        "cliquez",
        "ici",
        "en savoir plus",
        "lire la suite",
        "plus",
        "voir plus",
        "détails",
    }
)

#: Openings that carry no information. Twin of ``FILLER_OPENINGS`` there.
FILLER_OPENINGS: tuple[str, ...] = (
    "click here to ",
    "click here for ",
    "discover ",
    "check out ",
    "here is ",
    "cliquez ici pour ",
    "découvrez ",
    "voici ",
)

_WEIGHT_NAMES = ("a text link", "a chip", "an outlined button", "a filled button")


def label_of(act: Actionable) -> str:
    """The visible label, lowercase, without outer punctuation or arrows."""
    text = " ".join(act.text.replace(" ", " ").split()).lower()
    return text.strip(" .!?:…»«\"'→›>").strip()


def _vague(label: str) -> str | None:
    """Why ``label`` names no action, or ``None`` when it does."""
    if label in VAGUE_LABELS:
        return f"label {label!r} names no action"
    opening = next((f for f in FILLER_OPENINGS if label.startswith(f)), None)
    if opening and len(label) > len(opening):
        return f"label opens on {opening.strip()!r}"
    return None


def _body_actions(page: PageContent) -> list[Actionable]:
    """The page's own actions: links and buttons outside the shell, no utilities."""
    return [
        a
        for a in page.actionables
        if a.kind in ("link", "button")
        and a.landmark not in _SHELL
        and a.text.strip()
        and not is_utility(a, a.href)
    ]


def _carries(act: Actionable, spec: CtaSpec, page: PageContent) -> bool:
    """Whether ``act`` is an occurrence of the declared CTA."""
    return bool(act.href) and normalize(act.href, page.path) == normalize(spec.url)


def _outranked(page: PageContent, primary: CtaSpec) -> Finding | None:
    """``FIND010`` for one page, or ``None``."""
    body = _body_actions(page)
    own = [a for a in body if _carries(a, primary, page)]
    if not own:
        return None
    best = max(own, key=lambda a: style_weight(a)[0])
    weight = style_weight(best)[0]
    rivals = [a for a in body if not _carries(a, primary, page)]
    heavier = [a for a in rivals if style_weight(a)[0] > weight]
    if not heavier:
        return None
    rival = max(heavier, key=lambda a: style_weight(a)[0])
    return Finding(
        page.path,
        best.line,
        "FIND010",
        WARNING,
        f"the primary CTA {primary.label!r} is {_WEIGHT_NAMES[weight]}, while "
        f"{rival.text.strip()[:40]!r} is {_WEIGHT_NAMES[style_weight(rival)[0]]}: "
        "the reader's eye goes to the other one.",
        "Give the primary CTA the heaviest style of the page's body (filled, padded), "
        "and step the other actions down.",
    )


def _vague_labels(page: PageContent, plan: CtaPlan) -> list[Finding]:
    """``FIND011`` for one page."""
    out = []
    for act in page.actionables:
        spec = next((s for s in plan.ctas if not s.is_command and _carries(act, s, page)), None)
        why = _vague(label_of(act)) if spec else None
        if spec and why:
            out.append(
                Finding(
                    page.path,
                    act.line,
                    "FIND011",
                    WARNING,
                    f"CTA {spec.label!r}: {why}; a reader scanning reads its first two words.",
                    "Name the action and its object: 'Book a call', 'Download the report', "
                    "'Réserver un appel'.",
                )
            )
    return out


def look_rules(pages: list[PageContent], plan: CtaPlan | None, money: list[str]) -> list[Finding]:
    """``FIND010`` and ``FIND011`` on the money pages."""
    if plan is None or not plan.ctas:
        return []
    money_set = set(money)
    primary = next((s for s in plan.ctas if s.primary), None)
    out: list[Finding] = []
    for page in pages:
        if page.path not in money_set:
            continue
        if primary is not None and not primary.is_command:
            finding = _outranked(page, primary)
            if finding is not None:
                out.append(finding)
        out.extend(_vague_labels(page, plan))
    return out
