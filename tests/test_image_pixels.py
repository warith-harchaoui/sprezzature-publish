"""
test_image_pixels: the rules of ``scripts/_pixels.py`` that open the image
files (``SITE025`` HiDPI, ``SITE026`` layout shift, ``SITE027`` Open Graph
card), plus the builder that keeps ``md_to_html`` pages clear of them.

Every rule has a page that trips it and a page that must not.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import re
from pathlib import Path

import _pixels as px
import audit_site as au
import md_to_html as mh
from PIL import Image


def picture(path: Path, size: tuple[int, int]) -> Path:
    """A flat two-colour raster at ``path``."""
    im = Image.new("RGB", size, (30, 90, 200))
    im.paste((240, 200, 40), (0, 0, size[0] // 2, size[1]))
    im.save(path)
    return path


def page(body: str, head: str = "") -> str:
    return f'<!doctype html><html lang="en"><head><title>T</title>{head}</head><body>{body}</body></html>'


def rules_of(site: Path) -> list[str]:
    pages = sorted(site.glob("*.html"))
    og = {p: au.scan_page(p.read_text()).properties.get("og:image", "") for p in pages}
    return [f.rule for f in px.audit_pixels(pages, site, og)]


def test_a_1x_file_in_a_box_its_own_width_is_soft_on_a_2x_screen(tmp_path: Path) -> None:
    picture(tmp_path / "a.png", (400, 200))
    (tmp_path / "index.html").write_text(page('<img src="a.png" alt="" width="400" height="200">'))
    assert rules_of(tmp_path) == ["SITE025"]


def test_a_2x_file_or_a_2x_srcset_is_sharp(tmp_path: Path) -> None:
    picture(tmp_path / "a.png", (800, 400))
    picture(tmp_path / "b.png", (400, 200))
    picture(tmp_path / "b@2x.png", (800, 400))
    (tmp_path / "index.html").write_text(
        page(
            '<img src="a.png" alt="" width="400" height="200">'
            '<img src="b.png" srcset="b.png 1x, b@2x.png 2x" alt="" width="400" height="200">'
            '<img src="c.svg" alt="" width="400" height="200">'
        )
    )
    assert rules_of(tmp_path) == []


def test_a_box_of_the_wrong_shape_moves_the_text(tmp_path: Path) -> None:
    picture(tmp_path / "a.png", (800, 400))
    (tmp_path / "index.html").write_text(page('<img src="a.png" alt="" width="400" height="300">'))
    assert rules_of(tmp_path) == ["SITE026"]


def test_a_small_share_image_blurs_the_card(tmp_path: Path) -> None:
    picture(tmp_path / "card.png", (600, 315))
    (tmp_path / "index.html").write_text(
        page("", '<meta property="og:image" content="https://example.org/card.png">')
    )
    assert rules_of(tmp_path) == ["SITE027"]


def test_a_full_size_share_image_is_left_alone(tmp_path: Path) -> None:
    picture(tmp_path / "card.png", (1200, 630))
    (tmp_path / "index.html").write_text(
        page("", '<meta property="og:image" content="https://example.org/card.png">')
    )
    assert rules_of(tmp_path) == []


def test_a_built_page_reserves_each_image_and_blurs_it_in(tmp_path: Path) -> None:
    """The converter writes what the rules ask for, so its pages pass them."""
    src = tmp_path / "src"
    src.mkdir()
    picture(src / "hero.png", (1600, 800))
    picture(src / "fig.png", (300, 150))
    picture(src / "fig@2x.png", (600, 300))
    (src / "post.md").write_text("# Post\n\n![Hero](hero.png)\n\n![Figure](fig.png)\n")
    out = tmp_path / "site"
    assert mh.convert_one(src / "post.md", out).ok
    body = (out / "post.html").read_text()
    hero, fig = re.findall(r"<img\b[^>]*>", body)
    assert 'width="1600"' in hero and 'height="800"' in hero
    assert 'loading="lazy"' not in hero  # the first image is the hero
    assert "background:url(data:image/" in hero
    assert 'width="300"' in fig and 'height="150"' in fig
    assert 'srcset="fig.png 1x, fig@2x.png 2x"' in fig
    assert 'loading="lazy"' in fig and 'decoding="async"' in fig
    assert len(hero) < 1600  # the placeholder is a few hundred bytes


def test_a_remote_or_missing_image_is_left_as_written() -> None:
    body = '<p><img alt="x" src="https://example.org/a.png"><img alt="y" src="nope.png"></p>'
    assert px.dress_images(body, Path("/nonexistent")) == body


def test_the_site_audit_reports_the_pixel_rules(tmp_path: Path, capsys) -> None:
    """Wired into ``audit_site``: a directory audit carries them."""
    picture(tmp_path / "a.png", (400, 200))
    (tmp_path / "index.html").write_text(page('<img src="a.png" alt="" width="400" height="200">'))
    au.main([str(tmp_path), "--json"])
    assert "SITE025" in capsys.readouterr().out
