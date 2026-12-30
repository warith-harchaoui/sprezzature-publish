"""
test_a_narration_hint_fails_aloud — the model's hints fail soft, never silent.

``_llm_classify_segment`` caught every ``Exception`` and returned ``{}``, so
a typo in the code read exactly like a model server that was down, and
neither left a trace. Only the failures of the model call are soft now (the
server, the network, a reply that is not a JSON object), with one note on
stderr per run. A bug in the code raises.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import narrate_post
import pytest


def _segment(text: str) -> dict:
    return {
        "text": text,
        "kind": "paragraph",
        "heading_level": 0,
        "pause_before_ms": 0,
        "pause_after_ms": 300,
        "emotion": "neutral",
        "intensity": 0.5,
        "pace": "normal",
        "emphasis_word": "",
    }


SEGMENTS = [_segment("One."), _segment("Two."), _segment("Three.")]


@pytest.mark.parametrize(
    "failure",
    [RuntimeError("connection refused"), OSError("timed out")],
)
def test_a_model_that_is_down_leaves_the_segments_with_one_note(failure, monkeypatch, capsys):
    def chat(*_args, **_kwargs):
        raise failure

    monkeypatch.setattr(narrate_post, "_llm_chat", chat)
    out = narrate_post.enrich_with_llm([dict(s) for s in SEGMENTS], model="m")
    assert out == SEGMENTS
    err = capsys.readouterr().err
    assert err.count("\n") == 1
    assert str(failure) in err


@pytest.mark.parametrize("reply", ["not json", "[1, 2]", '"a string"'])
def test_a_reply_that_is_not_a_json_object_is_ignored(reply, monkeypatch, capsys):
    monkeypatch.setattr(narrate_post, "_llm_chat", lambda *_a, **_k: reply)
    out = narrate_post.enrich_with_llm([dict(s) for s in SEGMENTS], model="m")
    assert out == SEGMENTS
    assert capsys.readouterr().err.count("\n") == 1


def test_a_bug_in_the_code_is_not_mistaken_for_a_model_that_is_down(monkeypatch):
    def chat(*_args, **_kwargs):
        raise TypeError("unexpected keyword argument")

    monkeypatch.setattr(narrate_post, "_llm_chat", chat)
    with pytest.raises(TypeError):
        narrate_post.enrich_with_llm([dict(s) for s in SEGMENTS], model="m")
