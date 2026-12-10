"""
A cue's text cannot break the document it is written into.

Transcripts and model translations are text nobody vetted for the format.
Three things in a WebVTT payload break the track around the cue rather than
the cue itself: a blank line ends the cue, so every reader drops what
follows it; ``-->`` is forbidden, and a reader takes the line for a timing;
a bare ``<`` or ``&`` opens markup that is not there. The same holds for the
identifier line and the voice name, which sit on lines of their own.

Before 2026-12-10 the writer put the text down as it came, and a cue holding
"para one", a blank line and "para two" came back from its own reader as
"para one". These tests aim at the class: whatever the text, the document
reads back with every word, and writing what was read changes nothing.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from _vtt import Cue, parse, plain, write_srt, write_vtt  # noqa: E402

HOSTILE = [
    "para one\n\npara two",
    "a --> b",
    "x < y & z",
    "R&D &amp; <i>italic</i> &lt;kept&gt;",
    "שלום --> مرحبا",
    "  \n\n  last line only  \n",
]


@pytest.mark.parametrize("text", HOSTILE)
def test_every_word_survives_a_round_trip(text: str) -> None:
    """Whatever the payload, the reader gets every word back in one cue."""
    document = write_vtt([Cue(0, 1, text), Cue(1, 2, "next")])
    cues = parse(document)
    assert len(cues) == 2
    words = plain(text).replace("-->", "").split()
    seen = plain(cues[0].text).replace("→", "").split()
    assert seen == words


@pytest.mark.parametrize("text", HOSTILE)
def test_writing_what_was_read_changes_nothing(text: str) -> None:
    """Escaping is idempotent: a reference already escaped is not escaped twice."""
    document = write_vtt([Cue(0, 1, text, speaker="Ada")])
    assert write_vtt(parse(document)) == document


@pytest.mark.parametrize("text", HOSTILE)
def test_no_payload_line_looks_like_a_timing_or_is_blank(text: str) -> None:
    """Between a timing line and the blank line, nothing ends or opens a cue."""
    document = write_vtt([Cue(0, 1, text)])
    body = document.split("\n")[3:]
    payload = body[: body.index("")]
    assert payload and all(line.strip() and "-->" not in line for line in payload)


def test_a_bare_angle_bracket_is_escaped_and_markup_is_kept() -> None:
    """``<`` that is text becomes ``&lt;``; ``<i>`` stays a tag."""
    document = write_vtt([Cue(0, 1, "a < b <i>c</i> & d")])
    assert "a &lt; b <i>c</i> &amp; d" in document


@pytest.mark.parametrize("name", ["A>B", "Ada\n\nLovelace", "x --> y", "R&D"])
def test_a_voice_name_cannot_close_its_tag(name: str) -> None:
    """The voice tag reads back with the same text and one speaker."""
    cues = parse(write_vtt([Cue(0, 1, "hello", speaker=name)]))
    assert len(cues) == 1
    assert cues[0].text == "hello"
    assert cues[0].speaker and "\n" not in cues[0].speaker


def test_an_identifier_stays_one_line() -> None:
    """An identifier with a newline or an arrow is still one identifier."""
    cues = parse(write_vtt([Cue(0, 1, "hello", identifier="seg\n\n--> 3")]))
    assert len(cues) == 1
    assert cues[0].text == "hello"
    assert cues[0].identifier and "-->" not in cues[0].identifier


def test_subrip_loses_no_paragraph_either() -> None:
    """SubRip ends a cue on a blank line too."""
    document = write_srt([Cue(0, 1, "para one\n\npara two")])
    assert parse(document)[0].text == "para one\npara two"


def test_subrip_spells_out_webvtt_references() -> None:
    """SubRip has no character references; ``&amp;`` read from a WebVTT is ``&``."""
    assert "R&D" in write_srt([Cue(0, 1, "R&amp;D")])
