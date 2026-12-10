"""
Any logo gives a full icon set, and no flag value reaches head.html as markup.

Defect classes from the audit of 2026-12-10: a 32-pixel logo stayed 32
pixels in the middle of the 512 canvas, since ``thumbnail`` only shrinks;
``--theme-dark '"><script>…'`` was written into head.html as given; and a
missing source or ``--bg red`` ended in a traceback.
"""

from __future__ import annotations

from pathlib import Path

import favicons
import pytest
from PIL import Image


@pytest.fixture
def small_logo(tmp_path: Path) -> Path:
    path = tmp_path / "logo.png"
    Image.new("RGBA", (32, 32), (200, 30, 30, 255)).save(path)
    return path


def test_a_small_logo_fills_the_large_icons(small_logo: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert favicons.main([str(small_logo), "--out", str(out)]) == 0
    assert Image.open(out / "icon-512.png").getbbox() == (0, 0, 512, 512)


def test_a_theme_colour_that_is_markup_is_refused(small_logo: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    with pytest.raises(SystemExit) as stop:
        favicons.main([str(small_logo), "--out", str(out), "--theme-dark", '"><script>x'])
    assert stop.value.code == 2
    assert not (out / "head.html").exists()


@pytest.mark.parametrize("args", [["missing.png"], ["LOGO", "--bg", "red"]])
def test_a_bad_argument_is_a_usage_error(args: list[str], small_logo: Path, tmp_path: Path) -> None:
    argv = [
        str(small_logo) if a == "LOGO" else str(tmp_path / a) if a.endswith(".png") else a
        for a in args
    ]
    with pytest.raises(SystemExit) as stop:
        favicons.main([*argv, "--out", str(tmp_path / "out")])
    assert stop.value.code == 2
