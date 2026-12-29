"""
Every dependency carries a floor, never a ceiling.

The suite's rule since 2026-12-29: no ``<`` in a version specifier, in
``pyproject.toml`` or in any ``requirements*.txt``, and ``requires-python``
says ``>=3.10`` with no upper bound. A ceiling turns somebody else's release
into an install this package refuses, long after the reason for it is gone.

A ``python_version`` marker is not a ceiling on the dependency, so the part
after ``;`` is not read. One exception is named and kept, measured on
2026-12-29: ``mcp<2.0``. fastapi-mcp 0.4.0 crashes on mcp 2.4.1
(``Server.__init__() takes 2 positional arguments but 3 were given``); mcp 2.4
also pulls cryptography 51, which has no wheel for macOS x86_64.

Read with a regex rather than ``tomllib``, which is in the standard library
from 3.11 only while these packages support 3.10.

Author
------
Warith HARCHAOUI <warithmetics@deraison.ai>
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: Ceilings kept on purpose, each with the reason in this module's docstring.
ALLOWED_CEILINGS = frozenset({"mcp<2.0"})

_QUOTED = re.compile(r'"([^"\n]+)"')
_REQUIRES_PYTHON = re.compile(r'^requires-python\s*=\s*"([^"]+)"', re.M)


def _arrays(manifest: str) -> list[str]:
    """The dependency arrays of ``pyproject.toml``: base, extras, build."""
    found = re.findall(r"^(?:dependencies|requires)\s*=\s*\[(.*?)^\]", manifest, re.S | re.M)
    extras = re.search(r"^\[project\.optional-dependencies\]\n(.*?)(?=^\[)", manifest, re.S | re.M)
    if extras:
        found.append(extras.group(1))
    # One-line arrays, `dev = ["pytest>=8", ...]`, are caught by the extras block.
    return found


def _specifiers() -> list[tuple[str, str]]:
    """Every requirement this repository declares, with the file that says it."""
    out: list[tuple[str, str]] = []
    manifest = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for block in _arrays(manifest):
        body = re.sub(r"#[^\n]*", "", block)
        out += [("pyproject.toml", m.group(1)) for m in _QUOTED.finditer(body)]
    for path in sorted(ROOT.glob("requirements*.txt")):
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line and not line.startswith("-"):
                out.append((path.name, line))
    return out


def ceilings(requirements: list[tuple[str, str]]) -> list[str]:
    """The requirements whose version part holds a ``<``, markers excepted.

    >>> ceilings([("r.txt", "a>=1,<2"), ("r.txt", "b>=1; python_version < '3.11'")])
    ['r.txt: a>=1,<2']
    """
    bad = []
    for where, spec in requirements:
        version_part = spec.split(";", 1)[0].replace(" ", "")
        if "<" in version_part and version_part not in ALLOWED_CEILINGS:
            bad.append(f"{where}: {spec}")
    return bad


def test_there_are_requirements_to_read() -> None:
    """Non-vacuity: a reader that found nothing would pass the check below."""
    assert len(_specifiers()) >= 3


def test_no_dependency_carries_a_ceiling() -> None:
    bad = ceilings(_specifiers())
    assert not bad, "floors only (rule of 2026-12-29), these carry a `<`: " + ", ".join(bad)


def test_requires_python_has_a_floor_and_no_ceiling() -> None:
    found = _REQUIRES_PYTHON.search((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert found, "pyproject.toml declares no requires-python"
    assert found.group(1).replace(" ", "") == ">=3.10"


def test_the_reader_sees_a_ceiling() -> None:
    """Sabotage, inline: a reader that missed `<` would make the guard vacuous."""
    assert ceilings([("x", "mypy>=1.11,<3")]) == ["x: mypy>=1.11,<3"]
    assert ceilings([("x", "mcp<2.0")]) == []
