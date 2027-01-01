#!/usr/bin/env python3
"""
_capture
========

The first screen of a page at a device's size, with the boxes of its links
and buttons, through the Chrome DevTools protocol.

``--window-size`` alone does not give a phone's screen: headless Chrome
clamps a narrow window, lays the page out wider and crops it, which reads as
a page that overflows when it does not. ``Emulation.setDeviceMetricsOverride``
hands the page the device's viewport, as the phone would.

One Chrome, one tab, the pages loaded one after the other with a jittered
pause between loads: a capture sweep is paced like any other visit to a
server.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import base64
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: Device name -> (width, height, mobile), CSS pixels.
DEVICES: dict[str, tuple[int, int, bool]] = {
    "phone": (390, 844, True),
    "tablet": (820, 1180, True),
    "laptop": (1366, 768, False),
    "desktop": (1920, 1080, False),
}

#: Seconds a page gets to load, fonts and first animations included.
SETTLE = 6.0

#: Where Chrome or Chromium usually sits, per system, after PATH.
CHROME_PATHS = {
    "darwin": [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ],
    "win32": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ],
    "linux": ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"],
}

BOXES_JS = """JSON.stringify([...document.querySelectorAll('a,button,[role=button],input[type=submit]')]
  .map(e => { const r = e.getBoundingClientRect();
    return {text: (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().slice(0, 80),
            href: e.getAttribute('href') || '', cta: e.getAttribute('data-cta') || '',
            tag: e.tagName.toLowerCase(), type: e.getAttribute('type') || '',
            cls: typeof e.className === 'string' ? e.className : '',
            primary: e.hasAttribute('data-primary'),
            x: r.x, y: r.y, w: r.width, h: r.height}; })
  .filter(b => b.w > 0 && b.h > 0 && b.y < innerHeight && b.x < innerWidth))"""


@dataclass(frozen=True)
class Capture:
    """One first screen: the PNG on disk and the boxes on it."""

    url: str
    device: str
    png: Path
    boxes: list[dict[str, Any]]


def find_chrome() -> str:
    """The Chrome or Chromium binary: ``CHROME``, then PATH, then the usual places."""
    env = os.environ.get("CHROME")
    if env and Path(env).is_file():
        return env
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    platform = "linux" if sys.platform.startswith("linux") else sys.platform
    for path in CHROME_PATHS.get(platform, []):
        if Path(path).is_file():
            return path
    raise FileNotFoundError("no Chrome or Chromium found; set CHROME to its path")


class _Tab:
    """One DevTools websocket, calls answered in order."""

    def __init__(self, url: str) -> None:
        import websocket

        self.ws = websocket.create_connection(url, timeout=60)
        self.n = 0

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error'].get('message')}")
                return msg.get("result", {})


def _debugger_url(port: int) -> str:
    for _ in range(100):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2) as r:
                tabs = json.load(r)
            return next(t for t in tabs if t["type"] == "page")["webSocketDebuggerUrl"]
        except (OSError, StopIteration, ValueError):
            time.sleep(0.2)
    raise RuntimeError("Chrome did not open its DevTools port")


def capture(urls: list[str], out: Path, devices: list[str] | None = None) -> list[Capture]:
    """First screens of ``urls`` at each device size, PNGs written under ``out``."""
    out.mkdir(parents=True, exist_ok=True)
    names = devices or list(DEVICES)
    unknown = [d for d in names if d not in DEVICES]
    if unknown:
        raise ValueError(f"unknown device(s): {', '.join(unknown)}; known: {', '.join(DEVICES)}")
    profile = tempfile.mkdtemp(prefix="sprezzature-capture-")
    port = random.randint(9300, 9900)
    chrome = subprocess.Popen(
        [
            find_chrome(),
            "--headless=new",
            f"--remote-debugging-port={port}",
            f"--user-data-dir={profile}",
            "--hide-scrollbars",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    shots: list[Capture] = []
    try:
        tab = _Tab(_debugger_url(port))
        tab.call("Page.enable")
        for i, url in enumerate(urls):
            for name in names:
                w, h, mobile = DEVICES[name]
                tab.call(
                    "Emulation.setDeviceMetricsOverride",
                    width=w,
                    height=h,
                    deviceScaleFactor=1,
                    mobile=mobile,
                    screenWidth=w,
                    screenHeight=h,
                )
                tab.call("Page.navigate", url=url)
                time.sleep(SETTLE)
                png = out / f"{i:02d}-{name}.png"
                png.write_bytes(
                    base64.b64decode(tab.call("Page.captureScreenshot", format="png")["data"])
                )
                boxes = json.loads(
                    tab.call("Runtime.evaluate", expression=BOXES_JS, returnByValue=True)["result"][
                        "value"
                    ]
                )
                shots.append(Capture(url, name, png, boxes))
                time.sleep(random.uniform(1.5, 4.0))  # paced: one load at a time
    finally:
        chrome.terminate()
        shutil.rmtree(profile, ignore_errors=True)
    return shots
