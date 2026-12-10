"""
A read-along never overwrites the page it reads, and a bad environment is a message.

Defect classes from the audit of 2026-12-10: ``readalong --out .`` wrote over
the input page, against the promise of ``build`` and ``strip``; a page that
is not UTF-8 ended in a traceback; and ``SPREZZATURE_PUBLISH_PORT=abc``
broke even ``sprezzature-publish-mcp --help``.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import readalong


def test_out_on_the_page_folder_is_refused(tmp_path: Path) -> None:
    page = tmp_path / "page.html"
    original = "<html><body><p>Hello.</p></body></html>"
    page.write_text(original, encoding="utf-8")
    code = readalong.main([str(page), "--strip", "--out", str(tmp_path)])
    assert code == 2
    assert page.read_text(encoding="utf-8") == original


def test_a_page_that_is_not_utf8_is_a_message(tmp_path: Path) -> None:
    page = tmp_path / "page.html"
    page.write_bytes("<p>Crème</p>".encode("latin-1"))
    assert readalong.main([str(page), "--strip", "--out", str(tmp_path / "o")]) == 2


def test_a_port_that_is_not_a_number_is_a_usage_error() -> None:
    env = {**os.environ, "SPREZZATURE_PUBLISH_PORT": "abc"}
    code = "from sprezzature_publish.mcp import main; main(['--help'])"
    done = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120
    )
    assert "Traceback" not in done.stderr
    assert done.returncode == 0
