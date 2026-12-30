"""
test_a_bad_model_answer_is_never_cached — the FAQ cache holds usable replies only.

``model_drafter`` stored the model's raw reply before anything read it, so a
reply that was not JSON, or whose ``sources`` was not a list, sat in the
cache and came back on every later run with the same prompt. ``sources: 3``
then raised ``TypeError`` in ``draft_with_model``. The reply is now checked
inside the cached call, which raises on a bad one so nothing is stored, and
``draft_with_model`` reads ``sources`` only when it is a list.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import json

import _server
import faq
import pytest
from best_engine_ai_helper import llm

GOOD = json.dumps({"answer": "Acme is free.", "sources": [1]})
SOURCE = faq.Source(page="index.html", heading="", text="Acme is free.")
QUESTION = faq.Question("Is Acme free?", faq.EVALUATE, "hint")


@pytest.fixture
def drafter_with_replies(tmp_path, monkeypatch):
    """A drafter whose model replies, in turn, with ``replies``."""
    monkeypatch.setattr(faq, "CACHE_DIR", tmp_path / "faq")
    monkeypatch.delenv("SPREZZATURE_NO_CACHE", raising=False)
    monkeypatch.setattr(_server, "pick_default_model", lambda *_a, **_k: "m")
    monkeypatch.setattr(_server, "server_engine", lambda *_a, **_k: None)
    calls: list[str] = []

    def make(replies: list[str]):
        def chat(prompt, **_kwargs):
            calls.append(prompt)
            return replies[len(calls) - 1]

        monkeypatch.setattr(llm, "chat", chat)
        drafter = faq.model_drafter()
        assert drafter is not None
        return drafter, calls

    return make


@pytest.mark.parametrize(
    "bad",
    ["not json at all", json.dumps({"answer": "Acme is free.", "sources": 3}), "[1, 2]"],
)
def test_a_reply_that_cannot_be_read_is_asked_again_next_time(drafter_with_replies, bad):
    drafter, calls = drafter_with_replies([bad, GOOD])
    with pytest.raises(ValueError):
        drafter("the prompt")
    assert drafter("the prompt") == GOOD
    assert len(calls) == 2


def test_a_good_reply_is_still_cached(drafter_with_replies):
    drafter, calls = drafter_with_replies([GOOD, "never asked"])
    assert drafter("the prompt") == GOOD
    assert drafter("the prompt") == GOOD
    assert len(calls) == 1


def test_sources_that_are_not_a_list_do_not_crash_the_draft():
    def chat(_prompt: str) -> str:
        return json.dumps({"answer": "Acme is free.", "sources": 3})

    answer, picked, note = faq.draft_with_model(QUESTION, [SOURCE], "Acme", "en", chat)
    assert answer == ""
    assert picked == []
    assert note
