"""
``scripts/cta_attention.py``: the declared primary CTA found among the boxes of
a capture, and its reading turned into a finding. The captures are drawn here
and the model is a tiny ONNX graph whose attention is the brightness, so the
test needs neither Chrome nor the 90 MB model; the attention code itself
comes from sprezzature-ux-laws, and the test steps aside when it is missing.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from pathlib import Path

import cta_attention as ca
import pytest
from _capture import Capture
from cta import CtaSpec
from PIL import Image, ImageDraw

onnx = pytest.importorskip("onnx")
pytest.importorskip("sprezzature_ux_laws_scripts.attention")
from onnx import TensorProto, helper  # noqa: E402

SPEC = CtaSpec(label="Book a call", url="https://cal.example/discuss", primary=True)


@pytest.fixture
def model(tmp_path: Path) -> str:
    from sprezzature_ux_laws_scripts import attention as att

    nodes = [
        helper.make_node("ReduceMean", ["image", "axes"], ["grey"], keepdims=1),
        helper.make_node("Resize", ["grey", "", "", "sizes"], ["small"], mode="linear"),
        helper.make_node("Mul", ["small", "gain"], ["logits"]),
    ]
    inits = [
        helper.make_tensor("axes", TensorProto.INT64, [1], [1]),
        helper.make_tensor("sizes", TensorProto.INT64, [4], [1, 1, att.OUT, att.OUT]),
        helper.make_tensor("gain", TensorProto.FLOAT, [], [6.0]),
    ]
    graph = helper.make_graph(
        nodes,
        "brightness",
        [helper.make_tensor_value_info("image", TensorProto.FLOAT, [1, 3, att.SIDE, att.SIDE])],
        [helper.make_tensor_value_info("logits", TensorProto.FLOAT, [1, 1, att.OUT, att.OUT])],
        inits,
    )
    m = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 18)])
    m.ir_version = 9
    path = tmp_path / "tiny.onnx"
    onnx.save(m, path)
    return str(path)


def shot(tmp_path: Path, bright: tuple[int, int, int, int]) -> Capture:
    im = Image.new("RGB", (800, 400), (10, 10, 10))
    ImageDraw.Draw(im).rectangle(bright, fill=(255, 255, 255))
    png = tmp_path / "00-laptop.png"
    im.save(png)
    boxes = [
        {
            "text": "Book a call",
            "href": "https://cal.example/discuss?utm_source=x",
            "cta": "",
            "x": 40,
            "y": 300,
            "w": 160,
            "h": 60,
        },
        {"text": "Pricing", "href": "/pricing", "cta": "", "x": 600, "y": 20, "w": 120, "h": 40},
    ]
    return Capture("https://example.org/", "laptop", png, boxes)


def test_the_cta_is_found_by_its_destination_tracking_and_all() -> None:
    box = {"href": "https://cal.example/discuss?utm_source=newsletter", "cta": ""}
    assert ca.matches(box, SPEC, "https://example.org/")
    assert not ca.matches({"href": "/pricing", "cta": ""}, SPEC, "https://example.org/")
    assert ca.matches({"href": "", "cta": "primary"}, SPEC, "https://example.org/")


def test_a_cta_the_eye_reaches_first_draws_no_finding(tmp_path, model) -> None:
    reading = ca.read_capture(shot(tmp_path, (40, 300, 200, 360)), SPEC, model)
    assert reading.found and reading.order == 1 and reading.rule is None
    assert Path(reading.overlay).is_file()


def test_a_cta_the_eye_never_reaches_is_cta201(tmp_path, model) -> None:
    """The brightest thing on the screen is elsewhere: the gaze stays there."""
    reading = ca.read_capture(shot(tmp_path, (560, 10, 780, 120)), SPEC, model)
    assert reading.found and reading.rule in ("CTA201", "CTA202")
    assert reading.lift is not None and reading.lift < 1


def test_a_cta_missing_from_the_first_screen_is_cta203(tmp_path, model) -> None:
    capture = shot(tmp_path, (40, 300, 200, 360))
    capture = Capture(capture.url, capture.device, capture.png, capture.boxes[1:])
    reading = ca.read_capture(capture, SPEC, model)
    assert not reading.found and reading.rule == "CTA203"
