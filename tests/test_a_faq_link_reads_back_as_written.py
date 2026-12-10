"""
A link in a generated FAQ answer reads back with the label and URL it was given.

Defect class from the audit of 2026-12-10: the answer was written as
Markdown and read back with a naive pattern, so a CTA label holding ``]``
stayed raw ``[..](..)`` in the HTML and in the JSON-LD, a URL holding ``)``
was cut short, and a ``javascript:`` URL went straight into ``href``.
"""

from __future__ import annotations

import faq

LABEL = "Book a call [free]"
URL = "https://en.wikipedia.org/wiki/Price_(disambiguation)"


def test_brackets_in_a_label_and_parentheses_in_a_url_survive() -> None:
    link = faq.md_link(LABEL, URL)
    rendered = faq._md_inline_to_html(f"Answer. {link}")
    assert f">{LABEL}</a>" in rendered
    assert 'href="https://en.wikipedia.org/wiki/Price_%28disambiguation%29"' in rendered
    assert faq._md_to_text(link) == LABEL


def test_an_unsafe_scheme_never_becomes_a_link() -> None:
    assert faq.md_link("Click", "javascript:alert(1)") == "Click"
    assert faq.md_link("Click", " JavaScript:alert(1)") == "Click"
    rendered = faq._md_inline_to_html("[Click](javascript:alert)")
    assert "href" not in rendered
    assert faq.md_link("Mail", "mailto:a@b.org").startswith("[Mail](mailto:")
    assert faq.md_link("Docs", "/docs.html") == "[Docs](/docs.html)"
