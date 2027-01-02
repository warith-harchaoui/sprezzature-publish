"""
Floors only: no dependency spec of this repository carries a ceiling.

Warith HARCHAOUI's suite rule, 2026-12-29. A requirement names the oldest
release it needs and stops there; ``requires-python`` names ``>=3.10`` alone.
A ceiling copied from a dependency outlived its cause more than once in this
suite. Every suite helper capped Python below 3.14 until it no longer did,
while the bricks kept the copy. A ceiling also refuses a release nobody has
tried, which is a guess presented as a fact.

Two ceilings stay, each measured. ``mcp<2.0`` (2026-12-29): fastapi-mcp 0.4.0,
its latest release, crashes on mcp 2.4.1 (``Server.__init__() takes 2
positional arguments but 3 were given``). ``cryptography<49`` on Intel Macs
alone (2027-01-02): mcp 1.30 pulls it through pyjwt, its last wheel for macOS
x86_64 is 48.0.1, and newer ones are built from Rust sources, which fails on a
machine without the toolchain. Every other machine takes the latest.

An environment marker such as ``python_version < '3.11'`` says when a
requirement applies, not which releases it accepts, so markers are left alone.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from pathlib import Path

# pytest itself requires `packaging` and, under 3.11, `tomli`.
from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import SpecifierSet

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10: tomllib landed in 3.11
    import tomli as tomllib  # type: ignore[no-redef]

ROOT = Path(__file__).resolve().parent.parent

#: Operators that close a window from above.
CEILINGS = ("<", "<=", "~=")

#: The ceilings kept on purpose, with the reasons in this module's docstring:
#: name, clause, and the marker that has to come with it.
INTEL_MAC = 'sys_platform == "darwin" and platform_machine == "x86_64"'
ALLOWED = {("mcp", "<2.0", ""), ("cryptography", "<49", INTEL_MAC)}

#: Directories that hold no requirement of this repository.
SKIPPED_DIRS = {".git", ".venv", "venv", "node_modules", "build", "dist", "__pycache__"}


def _manifest() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _manifest_requirements() -> list[str]:
    data = _manifest()
    project = data.get("project", {})
    lines = list(project.get("dependencies", []))
    for extra in project.get("optional-dependencies", {}).values():
        lines.extend(extra)
    lines.extend(data.get("build-system", {}).get("requires", []))
    return lines


def _requirement_files() -> list[Path]:
    return sorted(
        path
        for path in ROOT.rglob("requirements*.txt")
        if not SKIPPED_DIRS.intersection(path.relative_to(ROOT).parts)
    )


def _file_requirements(path: Path) -> list[str]:
    lines = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split(" #", 1)[0].strip()
        if not line or line.startswith(("#", "-")):
            continue  # a comment, or a pip option such as -r or -e
        lines.append(line)
    return lines


def ceilings(lines: list[str]) -> list[str]:
    """The requirements of ``lines`` that close their window from above.

    A bare URL is not a version spec and is skipped; anything else that does
    not parse is an error, not a pass.
    """
    found = []
    for line in lines:
        try:
            requirement = Requirement(line)
        except InvalidRequirement:
            if "://" in line:
                continue
            raise
        marker = str(requirement.marker or "")
        for clause in requirement.specifier:
            kept = (requirement.name, str(clause), marker) in ALLOWED
            if clause.operator in CEILINGS and not kept:
                found.append(line)
    return found


def test_the_reader_sees_a_ceiling_and_lets_a_marker_pass() -> None:
    """Sabotage, inline: each shape the rule forbids is caught here."""
    assert ceilings(["os-helper>=4.4.0,<5"]) == ["os-helper>=4.4.0,<5"]
    assert ceilings(["mypy~=1.11"]) == ["mypy~=1.11"]
    assert ceilings(["os-helper>=4.4.0", "tomli; python_version < '3.11'"]) == []
    assert ceilings(["mcp<2.0"]) == []
    assert ceilings(["mcp<3"]) == ["mcp<3"]
    assert ceilings([f"cryptography<49; {INTEL_MAC}"]) == []
    assert ceilings(["cryptography<49"]) == ["cryptography<49"]  # everywhere is too wide


def test_an_intel_mac_gets_a_cryptography_it_can_install() -> None:
    """Without the bound, no brick installed there (measured 2027-01-02)."""
    lines = _manifest()["project"]["dependencies"]
    if not any(Requirement(line).name == "mcp" for line in lines):
        return
    bounds = [r for r in map(Requirement, lines) if r.name == "cryptography"]
    assert [str(r.marker) for r in bounds] == [INTEL_MAC]


def test_the_manifest_names_floors_only() -> None:
    lines = _manifest_requirements()
    assert lines, "pyproject.toml names no requirement, so nothing was checked"
    assert ceilings(lines) == []


def test_every_requirements_file_names_floors_only() -> None:
    offending = {
        str(path.relative_to(ROOT)): found
        for path in _requirement_files()
        if (found := ceilings(_file_requirements(path)))
    }
    assert offending == {}


def test_the_python_window_is_a_floor_alone() -> None:
    window = SpecifierSet(_manifest()["project"]["requires-python"])
    assert [str(c) for c in window] == [">=3.10"]
