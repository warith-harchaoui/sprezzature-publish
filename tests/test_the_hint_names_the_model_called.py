"""
When the model is unreachable, the hint names the model the call asked for.

``meta`` and ``plain`` told the reader to run ``best-engine-ai-helper pull``
"for this machine's model". That command ranks the hardware and pulls the
best model it finds, while both tools ask for the tag
:func:`_server.pick_default_model` resolves: on most machines the hint
pulled a model the next call would not use: the call failed again.

The hint now names the server and the model. It asks for nothing more than
an OpenAI-compatible server.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import _server
import meta_from_ollama
import plain_language
import pytest


def _unreachable(*_args, **_kwargs):
    raise RuntimeError("connection refused")


@pytest.fixture
def fixed_model(monkeypatch) -> str:
    monkeypatch.setenv("OLLAMA_MODEL", "the-model-called")
    monkeypatch.setenv("SPREZZATURE_NO_CACHE", "1")
    return _server.pick_default_model()


def test_plain_names_the_model_it_asked_for(fixed_model, monkeypatch, capsys) -> None:
    monkeypatch.setattr(plain_language, "_llm_chat", _unreachable)
    # rewrite() raises since /v1/plain answers 502 with it; main() exits 2.
    with pytest.raises(RuntimeError) as raised:
        plain_language.rewrite("Leverage our synergies today.", lang="en")
    err = str(raised.value)
    assert f"`{fixed_model}`" in err
    assert "Cannot reach the OpenAI-compatible server at" in err
    assert "ollama pull" not in err and "best-engine-ai-helper pull" not in err


def test_meta_names_the_model_it_asked_for(fixed_model, monkeypatch, capsys) -> None:
    monkeypatch.setattr(meta_from_ollama, "_llm_chat", _unreachable)
    code = meta_from_ollama.main(["--goal", "Landing page for a lab", "--lang", "en", "--no-cache"])
    assert code == 1
    err = capsys.readouterr().err
    assert f"`{fixed_model}`" in err
    assert "Cannot reach the OpenAI-compatible server at" in err
    assert "ollama pull" not in err and "best-engine-ai-helper pull" not in err
