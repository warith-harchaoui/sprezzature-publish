"""
The memo keys and the narration manifest keep the digests they were written with.

Three memo keys moved from ``hashlib.sha256`` to ``osh.hash_string(...,
algorithm="sha256")``. os-helper's own default is BLAKE2b: had the argument
been left out, every memoised model reply would have been asked again. The
manifest digest stays on hashlib (``_narrate`` keeps to the standard library),
and is pinned here all the same: a different one would read every entry as
stale and re-narrate every post. The values below were computed by the
hashlib code before the change.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import _narrate  # noqa: E402
import faq  # noqa: E402
import meta_from_ollama  # noqa: E402
import plain_language  # noqa: E402


def test_the_meta_key_is_unchanged() -> None:
    key = meta_from_ollama._cache_key("book a call", "Été à Paris", "Déraison", "fr", "mistral-5-nano")
    assert key == "a608b743f122a96a702158fa0ae92297"


def test_the_plain_language_key_is_unchanged() -> None:
    key = plain_language._cache_key("Le texte, été.", 8, "fr", ["Déraison", "AI"], "mistral-5-nano")
    assert key == "c76e9a8fe7a9aa3c1c3f287ad958997c"


def test_the_manifest_digest_is_unchanged() -> None:
    assert _narrate.source_sha256("Le café — été.") == (
        "43360f63c405766dc0a37b9b7a8a739db97db9c8a045c24d9fafa536edaf1a61"
    )


def test_the_faq_key_is_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    import _server
    import _wallet

    seen: list[str] = []

    def memoized(namespace: str, digest: str, compute: Any, **kwargs: Any) -> str:
        seen.append(digest)
        return "{}"

    monkeypatch.setattr(_wallet, "memoized", memoized)
    monkeypatch.setattr(_server, "pick_default_model", lambda: "mistral-5-nano")
    chat = faq.model_drafter()
    assert chat is not None
    chat("Quelle est la FAQ ?")
    assert seen == ["4179bbd404c41af1a5237f77112eca40"]
