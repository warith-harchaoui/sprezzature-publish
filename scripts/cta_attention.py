#!/usr/bin/env python3
"""
cta_attention
=============

Does anyone see the call to action? The declared CTAs of ``ctas.yaml``, read
on the first screen of each page at four device sizes by the attention model
of ``sprezzature-ux-laws``.

For each page and device: the share of the predicted attention the primary
CTA gets, its lift (that share over its part of the screen) and the rank at
which the predicted gaze first reaches it. Two findings, both warnings,
because the model predicts free viewing in the first seconds, not clicks:

``CTA201`` the primary CTA is on the first screen and the predicted gaze
does not reach it in its first fixations.
``CTA202`` the primary CTA gets less attention than its size would give it
(lift under 1).

A CTA below the fold on a device is reported as such (``CTA203``, info): the
first screen is all the model reads.

Usage
-----
::

    sprezzature-publish-cta-attention https://example.org/ --ctas ctas.yaml
    sprezzature-publish-cta-attention https://example.org/ https://example.org/pro.html --json

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import click

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _capture import DEVICES, Capture, capture  # noqa: E402
from _click import run_command, sprezzature_command  # noqa: E402
from cta import CtaPlan, CtaSpec, load_ctas, normalize  # noqa: E402
from os_helper.envelope import emit  # noqa: E402

from sprezzature_publish._contract import guard, wants_json  # noqa: E402

#: The first predicted fixations a primary CTA has to be reached within.
FIRST_LOOKS = 6


@dataclass(frozen=True)
class CtaReading:
    """The primary CTA on one page at one device size."""

    url: str
    device: str
    label: str
    found: bool
    share: float | None
    lift: float | None
    order: int | None
    rule: str | None
    overlay: str


def matches(box: dict[str, Any], spec: CtaSpec, page_url: str) -> bool:
    """A box is the CTA when its ``data-cta`` names it or its link goes to its URL."""
    if box.get("cta") and box["cta"].strip().lower() in (spec.label.lower(), "primary"):
        return True
    href = box.get("href") or ""
    return bool(href) and normalize(href, page_url) == normalize(spec.url, page_url)


def read_capture(shot: Capture, spec: CtaSpec, model: str | None) -> CtaReading:
    """The attention reading of the primary CTA on one capture."""
    try:
        from sprezzature_ux_laws_scripts import attention as att
    except ImportError as exc:
        raise ImportError(
            "the attention reading comes from sprezzature-ux-laws 1.7.0 or later: "
            "pip install -U sprezzature-ux-laws"
        ) from exc
    from PIL import Image

    image = Image.open(shot.png)
    density = att.predict(image, att.model_path(model))
    boxes = [
        att.Box(b["text"], b["x"], b["y"], b["w"], b["h"], b.get("href", ""), b.get("cta", ""))
        for b in shot.boxes
        if matches(b, spec, shot.url)
    ]
    heat = shot.png.with_name(shot.png.stem + "-attention.png")
    att.overlay(image, density, boxes).save(heat)
    if not boxes:
        return CtaReading(
            shot.url, shot.device, spec.label, False, None, None, None, "CTA203", str(heat)
        )
    readings = att.read_boxes(density, boxes)
    if not readings:  # every matching box lies outside the image: off the first screen
        return CtaReading(
            shot.url, shot.device, spec.label, False, None, None, None, "CTA203", str(heat)
        )
    best = max(readings, key=lambda r: r.share)
    rule = None
    if best.order is None or best.order > FIRST_LOOKS:
        rule = "CTA201"
    elif best.lift < 1:
        rule = "CTA202"
    return CtaReading(
        shot.url, shot.device, spec.label, True, best.share, best.lift, best.order, rule, str(heat)
    )


MESSAGES = {
    "CTA201": "the predicted gaze does not reach it in its first {n} fixations",
    "CTA202": "it gets less attention than its size would give it (lift {lift})",
    "CTA203": "it is not on the first screen at this size",
}


def render(readings: list[CtaReading]) -> str:
    lines = []
    for r in readings:
        head = f"{r.device:8s} {r.url}"
        if not r.found:
            lines.append(f"{head}  {r.rule}: {MESSAGES['CTA203']}")
            continue
        where = f"reached at fixation {r.order}" if r.order else "not reached"
        line = f"{head}  {r.share}% of attention, lift {r.lift}, {where}"
        if r.rule:
            line += f"  {r.rule}: " + MESSAGES[r.rule].format(n=FIRST_LOOKS, lift=r.lift)
        lines.append(line)
    return "\n".join(lines) + "\n"


@sprezzature_command(
    "sprezzature-publish-cta-attention",
    help=(
        "Predicted attention on the declared primary call to action, on the first "
        "screen of each page at phone, tablet, laptop and desktop sizes.\n\n"
        "URLS are the pages to read (http, https or file)."
    ),
)
@click.argument("urls", nargs=-1, required=True)
@click.option(
    "--ctas",
    "ctas_path",
    type=click.Path(path_type=Path),
    default=Path("ctas.yaml"),
    show_default=True,
    help="The declared CTAs.",
)
@click.option(
    "--device",
    "devices",
    multiple=True,
    type=click.Choice(list(DEVICES)),
    help="Device sizes to read (repeatable). Default: all four.",
)
@click.option(
    "--out",
    type=click.Path(path_type=Path),
    default=Path("cta-attention"),
    show_default=True,
    help="Folder for the captures and the heat overlays.",
)
@click.option("--model", default=None, help="ONNX attention model (default: ux-laws' own).")
@click.option("--json", "as_json", is_flag=True, help="Print the result as one JSON envelope.")
def cli(
    urls: tuple[str, ...],
    ctas_path: Path,
    devices: tuple[str, ...],
    out: Path,
    model: str | None,
    as_json: bool,
) -> int:
    """Capture, read, report; exit 1 when a primary CTA draws a finding."""
    if not ctas_path.is_file():
        raise FileNotFoundError(f"no {ctas_path}: declare the CTAs first (sprezzature-publish-cta)")
    plan: CtaPlan = load_ctas(ctas_path)
    spec = plan.primary
    if spec is None:
        raise ValueError(f"{ctas_path} declares no call to action")
    readings = [
        read_capture(s, spec, model) for s in capture(list(urls), out, list(devices) or None)
    ]
    if as_json:
        emit({"primary": asdict(spec), "readings": [asdict(r) for r in readings]})
    else:
        click.echo(render(readings), nl=False)
    return 1 if any(r.rule in ("CTA201", "CTA202") for r in readings) else 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; 2 when the reading cannot run."""
    return guard(lambda: run_command(cli, argv), as_json=wants_json(argv), failure_exit=2)


if __name__ == "__main__":
    raise SystemExit(main())
