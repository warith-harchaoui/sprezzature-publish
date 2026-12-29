"""
The command line borrows its envelope from os-helper without its weight.

Since lot 7 the JSON envelope ``{ok, data, error}`` comes from
``os_helper.envelope`` (os-helper 4.4.0), not from a copy in each brick.
``import os_helper`` would load requests, yaml and the rest of the helper;
``import os_helper.envelope`` is lazy and loads click and the standard library
only. This test holds that line for the modules a command imports first, in a
fresh interpreter, so that ``--help`` stays as quick as it was with the copy.

Author
------
Warith HARCHAOUI <warithmetics@deraison.ai>
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

#: What a light entry point never loads.
HEAVY = ("requests", "yaml")

MODULES = ("sprezzature_publish._contract", "sprezzature_publish.cli")


@pytest.mark.parametrize("module", MODULES)
def test_importing_the_command_line_loads_neither_requests_nor_yaml(module: str) -> None:
    code = (
        "import importlib, sys;"
        f"sys.path.insert(0, {str(ROOT)!r});"
        f"importlib.import_module({module!r});"
        f"print(' '.join(m for m in {HEAVY!r} if m in sys.modules))"
    )
    out = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "", f"{module} loads {out.stdout.strip()}"


def test_the_envelope_is_os_helpers() -> None:
    """The brick's own copy is gone: one envelope for the whole suite."""
    from os_helper import envelope

    assert callable(envelope.emit) and callable(envelope.fail)
    assert not list(ROOT.glob("*/_envelope.py"))
