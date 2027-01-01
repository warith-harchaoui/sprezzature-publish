"""
Three tools promise click and the standard library, and nothing else.

``CODING.md`` makes the promise for ``lint_markdown``, ``site_indexes`` and
``audit_site``: the lint is worth a pre-commit hook because it runs in
milliseconds with nothing heavy behind it, the indexes are text, and the
audit reads somebody else's site on a machine that has nothing else. Since
2026-11-01 every heavier dependency is in the base install, so nothing at
install time catches an ``import markdown`` slipped into one of them any more:
the import would simply work, and the promise would be gone in silence.

Read statically, at module level only. The lint's optional half
(``--ai``) imports a model client inside a function or a ``try``, which is
exactly the shape the promise allows.

Author
------
Warith HARCHAOUI <warithmetics@deraison.ai>
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"

#: The tools under the promise, and the siblings each may import because
#: they are themselves click and the standard library.
LIGHT = {
    # sprezzature_publish for its `_contract`, os_helper for its `envelope`:
    # the CLI contract of lot 7 (2026-12-28), click and the standard library
    # too, held below by `test_the_contract_modules_are_light` and, at run
    # time, by tests/test_the_envelope_stays_light.py.
    "lint_markdown": {"_click", "sprezzature_publish", "os_helper"},
    # _mdtext reads titles and summaries; PyYAML only inside load_yaml, which
    # the indexes call for front matter, so it is listed here and held to the
    # same promise below.
    "_mdtext": set(),
    "site_indexes": {"_click", "_mdtext", "sprezzature_publish"},
    # _speed holds the first-paint rules (SITE020-024), standard library only.
    "_speed": set(),
    # _pixels holds the image rules (SITE025-027); Pillow only inside a
    # function, and an audit without it skips those rules.
    "_pixels": {"_speed"},
    "audit_site": {
        "_click", "_pixels", "_speed", "site_indexes", "sprezzature_publish", "os_helper"
    },
}

PACKAGE = SCRIPTS.parent / "sprezzature_publish"

#: The package modules a light tool loads through `sprezzature_publish`.
LIGHT_PACKAGE = ("__init__", "_skill", "_contract")


def _top_level_imports(path: Path) -> set[str]:
    """First segment of every import statement that runs when the module loads."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


@pytest.mark.parametrize("tool", sorted(LIGHT))
def test_a_light_tool_imports_click_and_the_standard_library_only(tool: str) -> None:
    allowed = set(sys.stdlib_module_names) | {"__future__", "click"} | LIGHT[tool]
    extra = sorted(_top_level_imports(SCRIPTS / f"{tool}.py") - allowed)
    assert not extra, (
        f"{tool}.py imports {extra} at module level; CODING.md promises click and "
        f"the standard library only. Import it lazily behind the flag that needs it."
    )


@pytest.mark.parametrize("module", LIGHT_PACKAGE)
def test_the_contract_modules_are_light(module: str) -> None:
    # os_helper for `os_helper.envelope` alone, lazy since os-helper 4.4.0.
    allowed = set(sys.stdlib_module_names) | {"__future__", "click", "sprezzature_publish"}
    allowed |= {"os_helper"}
    extra = sorted(_top_level_imports(PACKAGE / f"{module}.py") - allowed)
    assert not extra, f"sprezzature_publish/{module}.py imports {extra} at module level"


def test_the_check_sees_imports_at_all() -> None:
    """A parser that found nothing would pass every tool."""
    assert {"click", "re", "sys"} <= _top_level_imports(SCRIPTS / "lint_markdown.py")
