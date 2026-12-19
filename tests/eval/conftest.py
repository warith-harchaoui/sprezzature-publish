"""
conftest.py — shared fixtures for the opt-in LLM-output evaluation suite.

Every test in :mod:`tests.eval` is marked ``@pytest.mark.eval`` and excluded
from the default ``pytest`` run (see ``pytest.ini``). Run the suite with::

    pytest -m eval

The fixtures here keep the eval tests friendly to contributors who do not
have a daemon or models on their machine:

- :func:`server_available` skips a test (rather than failing) when no
  OpenAI-compatible server answers at ``BEST_LLM_BASE_URL``.
- :func:`require_model` skips when the server cannot serve a given model.
- :func:`fixtures_dir` and :func:`eval_repo_root` resolve fixture paths
  the same way across all four eval modules.

These fixtures intentionally do **not** start a server or fetch models;
that is out of scope for a test session.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

# ── Path helpers ────────────────────────────────────────────────────────────

# ``tests/eval/conftest.py`` → repo root is three levels up.
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_FIXTURES = _REPO_ROOT / "tests" / "fixtures"


@pytest.fixture(scope="session")
def eval_repo_root() -> Path:
    """Return the repository root directory."""
    return _REPO_ROOT


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    """Return ``tests/fixtures/`` so each eval module resolves paths the same way."""
    return _FIXTURES


@pytest.fixture(scope="session")
def html_fixture(fixtures_dir: Path) -> Callable[[str], Path]:
    """Return a callable mapping a basename ``foo`` to ``fixtures/html/foo.html``."""

    def _lookup(name: str) -> Path:
        p = fixtures_dir / "html" / f"{name}.html"
        if not p.exists():
            pytest.skip(f"HTML fixture missing: {p}")
        return p

    return _lookup


@pytest.fixture(scope="session")
def image_fixture(fixtures_dir: Path) -> Callable[[str], Path]:
    """Return a callable mapping a basename ``foo`` to ``fixtures/images/foo.png|jpg``."""

    def _lookup(name: str) -> Path:
        for suffix in (".png", ".jpg", ".jpeg", ".webp"):
            p = fixtures_dir / "images" / f"{name}{suffix}"
            if p.exists():
                return p
        pytest.skip(f"Image fixture missing: tests/fixtures/images/{name}.*")

    return _lookup


@pytest.fixture(scope="session")
def audio_fixture(fixtures_dir: Path) -> Callable[[str], Path]:
    """Return a callable mapping a basename to ``fixtures/audio/<name>.wav``."""

    def _lookup(name: str) -> Path:
        p = fixtures_dir / "audio" / f"{name}.wav"
        if not p.exists():
            pytest.skip(
                f"Audio fixture missing: {p}. "
                f"See tests/fixtures/audio/README.md for how to provision it."
            )
        return p

    return _lookup


# ── Server-availability helpers ─────────────────────────────────────────────

# Module-level cache so we hit the server at most once per pytest session. The
# value is the model list from ``GET /v1/models`` when an OpenAI-compatible
# server answers, or ``None`` when none does. ``object()`` signals "not yet
# queried".
_MODELS_SENTINEL: object = object()
_MODELS_CACHE: object | list[str] | None = _MODELS_SENTINEL


def _served() -> list[str] | None:
    """The configured server's model ids, or ``None`` when it does not answer."""
    global _MODELS_CACHE
    if _MODELS_CACHE is _MODELS_SENTINEL:
        from best_engine_ai_helper import server

        _MODELS_CACHE = server.served_models(timeout=1.5)
    return _MODELS_CACHE  # type: ignore[return-value]


@pytest.fixture(scope="session")
def server_available() -> list[str]:
    """
    Skip the test cleanly when no OpenAI-compatible server answers.

    The address is best-engine-ai-helper's (``BEST_LLM_BASE_URL``). Returns
    the ids the server lists so a test can check that its model is there.
    """
    served = _served()
    if served is None:
        from best_engine_ai_helper import server

        pytest.skip(f"Cannot reach {server.describe()}.")
    return served


@pytest.fixture(scope="session")
def require_model(server_available: list[str]) -> Callable[[str], None]:
    """
    Return a callable that skips the test when the server cannot serve a model.

    A server that holds one model serves whatever is asked for (see
    ``best_engine_ai_helper.server.pick_model``); otherwise the id must be
    listed.
    """

    def _check(model: str) -> None:
        if len(server_available) != 1 and model not in server_available:
            pytest.skip(f"The server does not list `{model}`: {server_available}.")

    return _check
