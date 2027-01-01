"""
Every file of ``references/`` is byte for byte the one the skill ships.

``references/`` is what a reader of the repository opens;
``sprezzature_publish/skill/references/`` is what ``pip install`` puts where
an agent reads it. On 2027-01-01 they had drifted both ways: the skill's
``audit-site.md`` lacked the HiDPI, layout-shift and Open Graph rules, and
the repository's ``lint-markdown.md`` still named a local Ollama after the
skill had moved to ``BEST_LLM_BASE_URL``.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
REFERENCES = ROOT / "references"
SHIPPED = ROOT / "sprezzature_publish" / "skill" / "references"
NAMES = sorted(p.name for p in REFERENCES.glob("*.md"))


def test_both_folders_hold_the_same_files() -> None:
    assert NAMES == sorted(p.name for p in SHIPPED.glob("*.md"))


@pytest.mark.parametrize("name", NAMES)
def test_each_reference_is_the_one_the_skill_ships(name: str) -> None:
    assert (REFERENCES / name).read_bytes() == (SHIPPED / name).read_bytes(), (
        f"references/{name} and sprezzature_publish/skill/references/{name} differ: "
        "edit one, copy it over the other"
    )
