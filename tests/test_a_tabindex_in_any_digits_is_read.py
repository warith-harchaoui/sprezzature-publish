"""
test_a_tabindex_in_any_digits_is_read — a non-ASCII digit never crashes the reader.

``"²".isdigit()`` is true and ``int("²")`` raises ``ValueError``, so a page
with ``tabindex="²"`` used to crash the content reader, which turned
``/v1/cta`` and every route built on it into a 500. Only an ASCII integer is
a tabindex now; anything else is ignored, as a browser ignores it.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import _content as c
import pytest


@pytest.mark.parametrize("value", ["²", "-²", "٣", "--1", ""])
def test_a_tabindex_that_is_not_an_ascii_integer_makes_nothing_actionable(value):
    page = c.read_html(f'<main><div tabindex="{value}">Start</div></main>', "a.html")
    assert page.actionables == []


def test_a_zero_tabindex_still_makes_a_div_actionable():
    page = c.read_html('<main><div tabindex="0">Start</div></main>', "a.html")
    assert [a.text for a in page.actionables] == ["Start"]


def test_a_negative_tabindex_still_does_not():
    page = c.read_html('<main><div tabindex="-1">Start</div></main>', "a.html")
    assert page.actionables == []
