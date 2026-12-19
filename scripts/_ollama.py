"""
_ollama.py — former name of :mod:`_server`, kept so old imports still work.

Nothing here requires Ollama any more: every tool talks to an
OpenAI-compatible server through :mod:`_server`.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from _server import (  # noqa: F401
    BANNED_PREFIXES,
    LANG_INSTRUCTIONS,
    detect_lang,
    pick_default_model,
    server_engine,
    server_url,
    unreachable_hint,
)

#: Former name of :func:`_server.server_engine`.
ollama_engine = server_engine
