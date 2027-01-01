"""The levers of generative answers, counted on a page.

AGGARWAL et al. ("GEO: Generative Engine Optimization", KDD 2024,
https://arxiv.org/abs/2311.09735) rewrote pages in nine ways and measured how
often generative engines then showed them. Three ways stood out: adding
statistics, adding quotations and citing sources. This module counts the three
on a page, one by one, and how many of its figures have a source beside them,
which is what lets a reader check the figure.

It counts. It gives no single score, because the study measured each lever on
its own and never published a weight that would add them up.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import asdict, dataclass

import faq
from _content import Actionable, PageContent
from cta import CtaPlan, normalize, site_hosts

#: Twenty characters between quotation marks: shorter ones name a button.
_QUOTATION = re.compile(r"[“«\"][^”»\"]{20,}[”»\"]")
#: A line that only carries the source of the figure above it.
_SOURCE_LINE = re.compile(r"^\s*sources?\s*:", re.I)
#: A price is the site's own word, with no source to name.
_PRICE = re.compile(r"[$€£]\s?\d[\d\s.,]*[kKMBGT]?|\d[\d\s.,]*[kKMGT]?\s?[€$£]")
#: Landmarks a site repeats on every page: a link there cites nothing.
_SHELL = frozenset({"nav", "header", "footer"})


@dataclass(frozen=True)
class Levers:
    """What one page offers a generative engine to quote."""

    numbers: int
    sourced_numbers: int
    quotations: int
    sources: int

    def as_dict(self) -> dict[str, int]:
        return asdict(self)

    def line(self) -> str:
        """``2 numbers (1 beside a source), 1 quotation, 1 cited source``."""
        beside = f" ({self.sourced_numbers} beside a source)" if self.numbers else ""
        return (
            f"{_count(self.numbers, 'number')}{beside}, "
            f"{_count(self.quotations, 'quotation')}, {_count(self.sources, 'cited source')}"
        )


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def _sources(page: PageContent, plan: CtaPlan | None) -> list[Actionable]:
    """Links out of the site from the body, the calls to action left out."""
    hosts = site_hosts([page])
    asked = {normalize(c.url) for c in plan.ctas} if plan else set()
    return [
        a
        for a in page.actionables
        if a.href.startswith(("http://", "https://"))
        and urllib.parse.urlsplit(a.href).netloc.lower().removeprefix("www.") not in hosts
        and a.landmark not in _SHELL
        and normalize(a.href) not in asked
    ]


def _figures(text: str, page: PageContent) -> set[str]:
    """The statistics in ``text``: no price, and no year standing alone.

    ``2,048`` is lost with the years, being the same digits once its comma is
    gone. Missing one figure costs less than asking for the source of a date.
    """
    found = faq.claimed_numbers(_PRICE.sub(" ", text), page.literals)
    return {n for n in found if not re.fullmatch(r"(19|20)\d\d", n)}


def read_levers(page: PageContent, plan: CtaPlan | None) -> Levers:
    """Count the three levers on ``page``."""
    sources = _sources(page, plan)
    labels = [a.text for a in sources if a.text]

    def cites(text: str) -> bool:
        return any(label in text for label in labels)

    stated: set[str] = set()
    sourced: set[str] = set()
    for i, passage in enumerate(page.passages):
        figures = _figures(passage.text, page)
        stated |= figures
        below = page.passages[i + 1].text if i + 1 < len(page.passages) else ""
        if cites(passage.text) or (_SOURCE_LINE.match(below) and cites(below)):
            sourced |= figures
    return Levers(
        numbers=len(stated),
        sourced_numbers=len(sourced),
        quotations=len(_QUOTATION.findall(page.text)),
        sources=len({a.href for a in sources}),
    )
