"""
test_the_segments_file_never_outlives_the_run — cleanup in a ``finally``.

``run_engine`` writes ``.segments.json`` beside the narration for the engine
wrapper to read, then removed it after ``subprocess.run`` returned. When the
wrapper could not be started at all, ``subprocess.run`` raised and the file
stayed in the output folder.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import narrate_post
import pytest

SEGMENT = {
    "text": "One.",
    "kind": "paragraph",
    "heading_level": 0,
    "pause_before_ms": 0,
    "pause_after_ms": 300,
    "emotion": "neutral",
    "intensity": 0.5,
    "pace": "normal",
    "emphasis_word": "",
}


def test_the_segments_file_goes_even_when_the_wrapper_cannot_start(tmp_path, monkeypatch):
    monkeypatch.setattr(narrate_post, "_engine_command", lambda *_a, **_k: ["no-such-wrapper"])

    def cannot_start(*_args, **_kwargs):
        raise FileNotFoundError("no-such-wrapper")

    monkeypatch.setattr(narrate_post.subprocess, "run", cannot_start)
    with pytest.raises(FileNotFoundError):
        narrate_post.run_engine(
            "kokoro",
            segments=[SEGMENT],
            voice="v",
            voice_sample=None,
            out_dir=tmp_path,
        )
    assert not (tmp_path / ".segments.json").exists()
