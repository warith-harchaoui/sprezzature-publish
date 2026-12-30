"""
Every model call goes to the OpenAI-compatible server ``BEST_LLM_BASE_URL`` names.

The tools print "Cannot reach the OpenAI-compatible server at ..." when a call
fails, and the call must go to that same server: an earlier version named one
server in the message and sent the request to another. ``lint --ai`` went
further and posted to the server's HTTP API by hand, outside the routing every
other call takes.

Nothing beyond the OpenAI wire format may be required: each check points
``BEST_LLM_BASE_URL`` at a server that does not exist, intercepts the HTTP
layer, and reads where the request was sent and in which format.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import _ollama
import _server
import faq
import lint_markdown
import pytest

ELSEWHERE = "http://llm.elsewhere.test:9999"


@pytest.fixture
def elsewhere(monkeypatch):
    for var in (
        "SPREZZATURE_LLM_BASE_URL",
        "OLLAMA_URL",
        "BEST_LLM_BACKEND",
        "SPREZZATURE_LLM_BACKEND",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("BEST_LLM_BASE_URL", ELSEWHERE)
    monkeypatch.setenv("OLLAMA_MODEL", "some-model")
    monkeypatch.setenv("SPREZZATURE_NO_CACHE", "1")
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"choices": [{"message": {"content": json.dumps(["a"])}}]}
    resp.raise_for_status.return_value = None
    with patch("requests.post", return_value=resp) as post:
        yield post


def _urls(post) -> list[str]:
    return [str(c.args[0] if c.args else c.kwargs.get("url")) for c in post.call_args_list]


def _only_chat_completions(post) -> None:
    urls = _urls(post)
    assert urls, "no request was sent"
    assert all(u == f"{ELSEWHERE}/v1/chat/completions" for u in urls), urls


def test_the_engine_names_the_configured_server(elsewhere) -> None:
    engine = _server.server_engine("some-model")
    assert engine["backend"] == "openai"
    assert engine["base_url"] == ELSEWHERE
    assert engine["llm"]["model"] == engine["vlm"]["model"] == "some-model"


def test_the_old_module_name_still_resolves(elsewhere) -> None:
    assert _ollama.ollama_engine("m") == _server.server_engine("m")


def test_the_faq_drafter_calls_the_configured_server(elsewhere) -> None:
    drafter = faq.model_drafter(no_cache=True)
    assert drafter is not None
    # The fake server's reply is not a drafted answer, so the drafter refuses
    # it; the call it made first is what this case checks.
    with pytest.raises(ValueError, match="not JSON"):
        drafter("Say a.")
    _only_chat_completions(elsewhere)


def test_lint_ai_calls_the_configured_server_through_best_engine(elsewhere) -> None:
    import best_engine_ai_helper.llm as llm

    with patch.object(llm, "chat", wraps=llm.chat) as chat:
        lint_markdown.ai_caption_latex("E = mc^2", "en", "some-model")
    assert chat.called, "lint --ai bypassed best-engine-ai-helper"
    _only_chat_completions(elsewhere)


def test_a_server_with_one_model_is_used_without_a_tag(monkeypatch) -> None:
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.setenv("BEST_LLM_BASE_URL", ELSEWHERE)
    listing = MagicMock()
    listing.json.return_value = {"object": "list", "data": [{"id": "mistral-5-nano"}]}
    listing.raise_for_status.return_value = None
    with patch("requests.get", return_value=listing) as get:
        assert _server.pick_default_model() == "mistral-5-nano"
        assert _server.pick_default_model("vision") == "mistral-5-nano"
    assert all(str(c.args[0]) == f"{ELSEWHERE}/v1/models" for c in get.call_args_list)


def test_narration_hints_resolve_the_model_when_they_run(monkeypatch) -> None:
    """``--ai-hints`` reads the configured model at run time, not at import."""
    import narrate_post

    monkeypatch.setenv("BEST_LLM_BASE_URL", ELSEWHERE)
    monkeypatch.setenv("OLLAMA_MODEL", "hint-model")
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"choices": [{"message": {"content": json.dumps({"pace": "slow"})}}]}
    resp.raise_for_status.return_value = None
    segment = {
        "text": "Bonjour.",
        "kind": "paragraph",
        "heading_level": 0,
        "pause_before_ms": 0,
        "pause_after_ms": 300,
        "emotion": "neutral",
        "intensity": 0.5,
        "pace": "normal",
        "emphasis_word": "",
    }
    with patch("requests.post", return_value=resp) as post:
        out = narrate_post.enrich_with_llm([segment])
    assert out[0]["pace"] == "slow"
    assert post.call_args.kwargs["json"]["model"] == "hint-model"
    _only_chat_completions(post)


# ── the model asked for when nobody named one ─────────────────────────────


@pytest.mark.parametrize("kind", ["text", "vision"])
def test_a_blank_machine_asks_for_the_suite_model(
    kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not best-engine-ai-helper's own default, which is chosen for any user."""
    import _server
    from best_engine_ai_helper import config

    for key in (
        "OLLAMA_MODEL",
        "BEST_LLM_TEXT",
        "BEST_LLM_VISION",
        "SPREZZATURE_LLM_TEXT",
        "SPREZZATURE_LLM_VISION",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(config, "load_config", lambda: {})
    assert _server.named_model(kind) == "mistral-5-nano"
    monkeypatch.setattr(
        config, "load_config", lambda: {"BEST_LLM_TEXT": "s", "BEST_LLM_VISION": "s"}
    )
    assert _server.named_model(kind) == "s"
