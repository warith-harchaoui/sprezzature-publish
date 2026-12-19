"""
_server.py — the model server every tool in this package talks to.

The only requirement is an OpenAI-compatible server: one that answers
``POST /v1/chat/completions`` and ``GET /v1/models``. llama.cpp's
``llama-server``, vLLM, LM Studio, SGLang, TGI and Ollama under ``/v1`` all
qualify. The address, the model tags and the key come from
best-engine-ai-helper's resolver (``BEST_LLM_BASE_URL``, ``BEST_LLM_TEXT``,
``BEST_LLM_VISION``, ``BEST_LLM_API_KEY``; the legacy ``OLLAMA_URL`` is still
read as the address), so every tool here names and calls the same server.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import locale
import os

from best_engine_ai_helper import config as _config
from best_engine_ai_helper import server as _server

BANNED_PREFIXES: dict[str, tuple[str, ...]] = {
    "en": ("image of", "picture of", "photo of", "photograph of", "illustration of"),
    "fr": ("image de", "photo de", "photographie de", "illustration de"),
    "es": ("imagen de", "foto de", "fotografía de"),
    "de": ("bild von", "foto von", "darstellung von"),
    "it": ("immagine di", "foto di"),
    "pt": ("imagem de", "foto de"),
    "nl": ("afbeelding van", "foto van"),
    "ar": ("صورة لـ", "صورة من"),
    "ja": ("の画像", "の写真"),
    "zh": ("的图片", "的照片"),
}


#: The language line of a prose prompt (``meta``, ``plain``, ``faq``). It
#: was copied from the alt-text tool with its wording, so every rewrite, meta
#: description and FAQ answer was asked to be "the alt text in English".
LANG_INSTRUCTIONS: dict[str, str] = {
    "en": "Write in English.",
    "fr": "Rédige en français.",
    "es": "Escribe en español.",
    "de": "Schreibe auf Deutsch.",
    "it": "Scrivi in italiano.",
    "pt": "Escreva em português.",
    "nl": "Schrijf in het Nederlands.",
    "ar": "اكتب باللغة العربية.",
    "ja": "日本語で書いてください。",
    "zh": "用中文写。",
}


def server_url() -> str:
    """The server's base URL, resolved at call time so an env change is seen."""
    return _config.base_url()


def server_engine(model: str) -> dict:
    """The ``engine=`` to hand ``best_engine_ai_helper.llm.chat`` for this server.

    Text and image prompts both go to ``model`` on :func:`server_url`, over the
    OpenAI wire format. The error message and the call name the same server.
    """
    return _server.engine(text=model, vision=model, base_url=server_url())


def pick_default_model(kind: str = "text") -> str:
    """Return the model id to send for a ``"text"`` or ``"vision"`` prompt.

    ``OLLAMA_MODEL`` is honoured first as a bare test seam. Otherwise
    :func:`named_model`, swapped for the server's own model when the server
    holds exactly one (``llama-server -m``), so a single running model works
    with nothing else set.
    """
    if seam := os.environ.get("OLLAMA_MODEL"):
        return seam
    return _server.pick_model(named_model(kind), _server.served_models(server_url()))


#: The suite's local model, used when nobody named one.
DEFAULT_MODEL: str = "mistral-5-nano"


def named_model(kind: str = "text") -> str:
    """Return the tag the user named for ``kind``, else :data:`DEFAULT_MODEL`.

    ``BEST_LLM_TEXT`` or ``BEST_LLM_VISION`` (legacy ``SPREZZATURE_LLM_*``),
    from the environment, then from the selection best-engine-ai-helper saved.
    Its built-in default is skipped on purpose: that one is chosen for any
    user of the package (an Ollama model), while this suite runs on
    ``mistral-5-nano``.
    """
    stem = "VISION" if kind == "vision" else "TEXT"
    keys = (f"BEST_LLM_{stem}", f"SPREZZATURE_LLM_{stem}")
    for key in keys:
        if value := os.environ.get(key, "").strip():
            return value
    saved = _config.load_config()
    for key in keys:
        value = saved.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return DEFAULT_MODEL


def unreachable_hint(model: str, error: object | None = None) -> str:
    """The message printed when the server does not answer, naming the model called."""
    detail = f", or it returned an error: {error}" if error else ""
    return (
        f"Cannot reach {_server.describe(server_url())}{detail}\n"
        f"Start an OpenAI-compatible server that serves `{model}` "
        f"(llama-server, vLLM, LM Studio, Ollama...)."
    )


def detect_lang() -> str:
    """Detect the desired output language as a two-letter code."""
    raw: str | None = (
        os.environ.get("ALT_LANG") or os.environ.get("LC_ALL") or os.environ.get("LANG")
    )
    if not raw:
        try:
            raw, _ = locale.getlocale()
        except (TypeError, ValueError):
            raw = "en"
    raw = (raw or "en").lower()
    return raw.split("_")[0].split(".")[0][:2]
