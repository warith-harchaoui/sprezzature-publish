"""
_vtt: one WebVTT, read and written in one place.

This suite had four WebVTT writers and two readers. Three writers lived in
this package — ``captions_from_whisper``, ``caption_diarize`` and
``translate_captions`` — and a fourth in ``sprezzature-publish``'s narration
engine, which emits the same format for the opposite reason: captions make
sound readable, narration makes text audible, and both land as a timed text
track beside an audio file.

Four implementations of one format is four places for a timestamp to be
rounded differently, and the differences were not cosmetic. They are kept
here rather than flattened, because each one exists for a reason:

* **Voice tags.** ``caption_diarize`` emits ``<v Name>`` once speakers are
  attributed. ``translate_captions`` deliberately does not: W3C reserves
  voice tags for the same-language ``captions`` track, and a translated
  subtitle track is dialogue. Hence ``voices=False`` rather than a guess
  from whether a speaker happens to be set.
* **Identifiers.** The narration path writes each cue's segment index as the
  WebVTT identifier — the line before the timings — which is what lets a page
  highlight the right block without matching on text. Nothing else needs
  them, so an unset ``identifier`` emits nothing.
* **Line structure.** The older reader joined a cue's lines with a space.
  That is right for a merger and wrong for an auditor: ``audit_captions``
  checks line count and line width, and cannot do either on a cue whose
  lines have been glued together. So :func:`parse` keeps the newlines and
  the caller joins if it wants to.

Stdlib only, as every helper in this package is.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace

#: ``HH:MM:SS.mmm --> HH:MM:SS.mmm``, with the hour optional and either
#: decimal separator, so one expression reads WebVTT and SubRip alike.
_TIME = r"(?:(?P<{p}h>\d+):)?(?P<{p}m>\d{{2}}):(?P<{p}s>\d{{2}})[.,](?P<{p}ms>\d{{3}})"
TIMESTAMP_RE = re.compile(
    _TIME.format(p="") + r"\s*-->\s*" + _TIME.format(p="e"),
)

#: Milliseconds added before truncating a timestamp, to absorb the error of
#: ``seconds * 1000`` in binary floating point. Far below a millisecond, so
#: it never turns a truncation into a rounding.
_FLOAT_EPSILON_MS = 1e-6

#: A voice tag introducing a speaker: ``<v Ada Lovelace>Hello``.
VOICE_RE = re.compile(r"^<v\s+([^>]+)>\s*")

#: How a voice tag is written back out.
VOICE_CUE = "<v {name}>{text}"

#: The markup WebVTT defines inside a cue: class, italic, bold, underline,
#: voice, language and ruby spans, and the inline karaoke timestamps. Anything
#: else that starts with ``<`` is text, and has to be written ``&lt;``.
TAG_RE = re.compile(
    r"</?(?:c|i|b|u|v|lang|ruby|rt)(?:[.\s][^<>\n]*)?>|<\d[\d:.]*>"
)

#: An ``&`` that already opens a character reference is left alone, so
#: writing a document this module read does not escape it twice.
_ENTITY_RE = re.compile(r"&(?:[A-Za-z][A-Za-z0-9]*|#[0-9]+|#[xX][0-9A-Fa-f]+);")

#: The named references WebVTT knows, which SubRip does not: a SubRip writer
#: has to spell them out as the characters they stand for.
_ENTITIES = {
    "&amp;": "&", "&lt;": "<", "&gt;": ">",
    "&nbsp;": "\u00a0", "&lrm;": "\u200e", "&rlm;": "\u200f",
}


def plain(text: str) -> str:
    """The words a viewer sees: markup removed, character references spelled out.

    Counting characters for a reading speed, or words for an error rate, on
    the raw payload counts ``<i>`` and ``<c.yellow>`` as if somebody had to
    read them. They are not on screen, so they are not counted.
    """
    out = TAG_RE.sub("", text)
    for entity, char in _ENTITIES.items():
        out = out.replace(entity, char)
    return out


def _payload(text: str, *, vtt: bool) -> str:
    """Make cue text safe to put between a timing line and the blank line.

    Three things in a payload break the document around it rather than the
    cue itself. A blank line ends the cue, so whatever follows it was dropped
    by every reader, this module's included. ``-->`` is forbidden in a WebVTT
    payload, and a reader that meets it takes the line for a new timing. A
    bare ``<`` or ``&`` opens markup that is not there. Transcripts and model
    translations produce all three, and nothing upstream promises otherwise.
    """
    lines = [line.rstrip() for line in text.strip().splitlines() if line.strip()]
    lines = [line.replace("-->", "\u2192") for line in lines]
    if vtt:
        lines = [_escape(line) for line in lines]
    else:
        lines = [_spell_entities(line) for line in lines]
    return "\n".join(lines)


def _escape(line: str) -> str:
    """Escape ``&`` and ``<`` that are text, keep the ones that are markup."""
    out: list[str] = []
    cursor = 0
    for tag in TAG_RE.finditer(line):
        out.append(_escape_text(line[cursor:tag.start()]))
        out.append(tag.group(0))
        cursor = tag.end()
    out.append(_escape_text(line[cursor:]))
    return "".join(out)


def _escape_text(chunk: str) -> str:
    parts: list[str] = []
    cursor = 0
    for entity in _ENTITY_RE.finditer(chunk):
        parts.append(chunk[cursor:entity.start()].replace("&", "&amp;").replace("<", "&lt;"))
        parts.append(entity.group(0))
        cursor = entity.end()
    parts.append(chunk[cursor:].replace("&", "&amp;").replace("<", "&lt;"))
    return "".join(parts)


def _spell_entities(line: str) -> str:
    for entity, char in _ENTITIES.items():
        line = line.replace(entity, char)
    return line


def _one_line(value: object, *, forbidden: str = "") -> str:
    """An identifier or a voice name: one line, no ``-->``, none of `forbidden`."""
    text = " ".join(str(value).split()).replace("-->", "\u2192")
    for char in forbidden:
        text = text.replace(char, "")
    return text.strip()


@dataclass(frozen=True)
class Cue:
    """One timed piece of text.

    Attributes
    ----------
    start, end : float
        Seconds from the beginning of the media.
    text : str
        The caption. Newlines are significant: a renderer breaks lines where
        they are, and the audit rules count them.
    speaker : str or None
        Who is speaking, when that has been worked out. Written as a
        ``<v Name>`` tag only when the caller asks for voices.
    identifier : str or None
        The optional WebVTT cue identifier, written on the line before the
        timings. The narration path uses it to carry a segment index, so a
        page can follow along without matching on text.
    """

    start: float
    end: float
    text: str
    speaker: str | None = None
    identifier: str | None = None

    @property
    def duration(self) -> float:
        return self.end - self.start

    @property
    def lines(self) -> list[str]:
        """The cue's lines, as a renderer will break them."""
        return [line for line in self.text.splitlines() if line.strip()]

    def collapsed(self) -> Cue:
        """The same cue with its text on one line.

        A blank line ends a cue, so a hard-wrapped payload would split one
        cue into two. Callers that assemble text from a document rather than
        from a transcript want this before writing.
        """
        return replace(self, text=" ".join(self.text.split()))


def format_timestamp(seconds: float, *, srt: bool = False) -> str:
    """
    Format seconds as ``HH:MM:SS.mmm`` (WebVTT) or ``HH:MM:SS,mmm`` (SubRip).

    Negative input clamps to zero: a negative timestamp is never meaningful
    and a renderer's behaviour on one is undefined rather than obvious.
    """
    # Truncated, not rounded. Rounding up lets a cue claim to start before
    # the sample that actually starts it — half a millisecond early is still
    # early, and for narration the highlight then lands on a word the voice
    # has not reached. The narration path had worked this out and the caption
    # path had not; consolidating the two meant picking the one with a
    # reason, not the one that was written first.
    # The epsilon is for binary floating point only: ``1.001 * 1000`` is
    # ``1000.9999999999999``, and a bare truncation wrote ``1.000``.
    total_ms = max(0, math.floor(seconds * 1000 + _FLOAT_EPSILON_MS))
    hours, rest = divmod(total_ms, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    separator = "," if srt else "."
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{separator}{millis:03d}"


def from_centiseconds(value: int) -> float:
    """Convert a pywhispercpp timestamp (10-ms units) to seconds."""
    return value / 100.0


def _seconds(hours: str | None, minutes: str, secs: str, millis: str) -> float:
    return int(hours or 0) * 3600 + int(minutes) * 60 + int(secs) + int(millis) / 1000


def parse(text: str, *, ordered: bool = True) -> list[Cue]:
    """
    Read a WebVTT or SubRip document into cues.

    Both formats are accepted because this package writes both, and a reader
    holding one has no reason to convert it before doing anything with it.

    A ``<v Name>`` tag is lifted into :attr:`Cue.speaker` rather than left in
    the text, so a caller that re-writes the cue does not double-tag it — and
    one that does not want voices simply never asks for them.

    Newlines inside a cue are preserved. Callers that want a single line call
    :meth:`Cue.collapsed`.

    Cues come back sorted by time unless ``ordered=False``. Every caller that
    merges or renders wants the sort; the auditor does not, because a track
    whose cues are out of order is a defect it has to see, and a sorted copy
    hides it.
    """
    cues: list[Cue] = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        match = TIMESTAMP_RE.match(lines[index].strip())
        if not match:
            index += 1
            continue
        groups = match.groupdict()
        start = _seconds(groups["h"], groups["m"], groups["s"], groups["ms"])
        end = _seconds(groups["eh"], groups["em"], groups["es"], groups["ems"])

        # A WebVTT identifier sits on the line before the timings; so does a
        # SubRip sequence number. Both are the cue's name, and neither is its
        # text.
        identifier: str | None = None
        if index > 0:
            previous = lines[index - 1].strip()
            if previous and not TIMESTAMP_RE.match(previous):
                identifier = previous

        cursor = index + 1
        body: list[str] = []
        speaker: str | None = None
        while cursor < len(lines) and lines[cursor].strip() != "":
            line = lines[cursor]
            voice = VOICE_RE.match(line.strip())
            if voice is not None:
                speaker = voice.group(1).strip()
                line = VOICE_RE.sub("", line.strip())
            body.append(line.rstrip())
            cursor += 1

        cues.append(Cue(
            start=start,
            end=end,
            text="\n".join(body).strip(),
            speaker=speaker,
            identifier=identifier,
        ))
        index = cursor + 1

    if ordered:
        cues.sort(key=lambda cue: (cue.start, cue.end))
    return cues


def write_vtt(cues: list[Cue], *, voices: bool = True) -> str:
    """
    Render cues as a WebVTT document.

    Parameters
    ----------
    cues : list of Cue
        Timed text. Cues with no text are dropped: a timed blank box is on
        screen for its full duration and says nothing.
    voices : bool, optional
        Write ``<v Name>`` tags for cues that carry a speaker. Default
        ``True``. Pass ``False`` for a translated subtitle track: W3C
        reserves voice tags for the same-language ``captions`` track.

    Returns
    -------
    str
        A WebVTT document, ready to write to a ``.vtt`` file.
    """
    out: list[str] = ["WEBVTT", ""]
    for cue in cues:
        text = _payload(cue.text, vtt=True)
        if not text:
            continue
        identifier = _one_line(cue.identifier) if cue.identifier else ""
        if identifier:
            out.append(identifier)
        out.append(
            f"{format_timestamp(cue.start)} --> {format_timestamp(cue.end)}"
        )
        name = _one_line(cue.speaker, forbidden="<>&") if cue.speaker else ""
        out.append(VOICE_CUE.format(name=name, text=text) if voices and name else text)
        out.append("")
    return "\n".join(out)


def write_srt(cues: list[Cue]) -> str:
    """
    Render cues as a SubRip document.

    SubRip has no voice tags, so a speaker is written as a plain prefix —
    the convention every player renders and no player hides.
    """
    out: list[str] = []
    number = 1
    for cue in cues:
        text = _payload(cue.text, vtt=False)
        if not text:
            continue
        out.append(str(number))
        out.append(
            f"{format_timestamp(cue.start, srt=True)} --> "
            f"{format_timestamp(cue.end, srt=True)}"
        )
        speaker = _one_line(cue.speaker) if cue.speaker else ""
        out.append(f"{speaker}: {text}" if speaker else text)
        out.append("")
        number += 1
    return "\n".join(out)


# ── Speech: the other direction ────────────────────────────────────────────
#
# Captions turn sound into timed text; narration turns text into timed sound.
# The second needs one thing the first does not: something that counts
# samples while an engine concatenates audio, so the result can say *where*
# each sentence landed. Without it a page can play a narration and cannot
# follow it.


@dataclass(frozen=True)
class SpeechCue:
    """One narrated unit, with the slice of audio that speaks it.

    Named apart from :class:`Cue` because it is a different thing: ``Cue`` is
    the caption format's unit, this is a position in a synthesised recording.
    They meet when a narration is written out as WebVTT, and the adapter is
    one comprehension.

    ``index`` is the position in the **original** segment list, not in the
    audio. The two differ: segments whose text is empty after cleaning are
    skipped rather than synthesised, so counting emitted pieces drifts from
    counting segments. Carrying the original index is what lets a page map a
    cue back to the block it came from.
    """

    index: int
    text: str
    start_seconds: float
    end_seconds: float


class Timeline:
    """Accumulates durations while an engine accumulates audio.

    Two problems, one object.

    The first is that ``pause_before_ms`` was computed by everything and
    applied by nothing: it was set from the structural baselines, asked of
    the model by name, clamped on the way back — and then both engine
    wrappers appended silence for ``pause_after_ms`` only. The silence that
    sets a heading apart from what precedes it was computed, stored, and
    dropped. Both wrappers had their own copy of the same loop, which is how
    one omission became two. This object is why there is now one loop.

    The second is that nothing recorded *where* each segment ended up, so a
    page could play the narration but not follow it. The offsets are exact
    and already known at concatenation time; this just keeps them.

    Deliberately numpy-free: it counts samples and the caller holds the
    arrays, so this module stays importable with nothing but the standard
    library.

    Examples
    --------
    >>> timeline = Timeline(1000)
    >>> timeline.silence(500)
    500
    >>> timeline.speech(2000, index=0, text="Hello.")
    >>> timeline.silence(250)
    250
    >>> [(c.start_seconds, c.end_seconds) for c in timeline.cues]
    [(0.5, 2.5)]
    >>> timeline.total_seconds
    2.75
    """

    def __init__(self, sample_rate_hz: int) -> None:
        self.sample_rate_hz = int(sample_rate_hz)
        self._samples = 0
        self._cues: list[SpeechCue] = []

    def silence(self, milliseconds: float) -> int:
        """Advance the clock by `milliseconds`; return the samples to append.

        Returning the count rather than an array is what keeps this module
        numpy-free. A caller that ignores the return value desynchronises the
        timeline from its own audio, which is why both engines append exactly
        what this hands back.
        """
        count = int(self.sample_rate_hz * max(0.0, float(milliseconds)) / 1000.0)
        self._samples += count
        return count

    def speech(self, sample_count: int, *, index: int, text: str) -> None:
        """Record that `sample_count` samples of audio speak `text`."""
        start = self._samples / float(self.sample_rate_hz)
        self._samples += int(sample_count)
        end = self._samples / float(self.sample_rate_hz)
        self._cues.append(
            SpeechCue(index=index, text=text, start_seconds=start, end_seconds=end)
        )

    @property
    def cues(self) -> list[SpeechCue]:
        """Every recorded cue, in playback order."""
        return list(self._cues)

    @property
    def total_seconds(self) -> float:
        """Length of the audio described so far, silences included."""
        return self._samples / float(self.sample_rate_hz)


def speech_to_vtt(cues: list[SpeechCue]) -> str:
    """Render narration cues as WebVTT.

    The bridge between the two halves of this module. Each cue carries its
    segment index as the WebVTT *identifier* — the line before the timings —
    which is what lets a page highlight the right block without matching on
    text, and the text is collapsed onto one line because a blank line ends a
    cue and a hard-wrapped payload would split one cue into two.
    """
    return write_vtt([
        Cue(
            start=cue.start_seconds,
            end=cue.end_seconds,
            text=cue.text,
            identifier=str(cue.index),
        ).collapsed()
        for cue in cues
    ])
