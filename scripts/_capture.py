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
import time
import urllib.parse
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import os_helper as osh

#: Device name -> (width, height, mobile), CSS pixels.
DEVICES: dict[str, tuple[int, int, bool]] = {
    "phone": (390, 844, True),
    "tablet": (820, 1180, True),
    "laptop": (1366, 768, False),
    "desktop": (1920, 1080, False),
}

#: The most seconds a page gets to fire its load event.
SETTLE = 6.0

#: Where Chrome or Chromium is usually installed, by ``sys.platform``, after PATH.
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
  .filter(e => !e.checkVisibility || e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true}))
  .map(e => { const r = e.getBoundingClientRect();
    return {text: (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().slice(0, 80),
            href: e.getAttribute('href') || '', cta: e.getAttribute('data-cta') || '',
            tag: e.tagName.toLowerCase(), type: e.getAttribute('type') || '',
            cls: typeof e.className === 'string' ? e.className : '',
            primary: e.hasAttribute('data-primary'),
            x: r.x, y: r.y, w: r.width, h: r.height}; })
  .filter(b => b.w > 0 && b.h > 0 && b.x + b.w > 0 && b.y + b.h > 0
    && b.y < innerHeight && b.x < innerWidth))"""

#: Seconds a page gets after its load event for fonts and entrance animations.
AFTER_LOAD = 1.0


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
    for path in CHROME_PATHS.get(sys.platform, []):
        if Path(path).is_file():
            return path
    raise FileNotFoundError("no Chrome or Chromium found; set CHROME to its path")


class _Tab:
    """One DevTools websocket, calls answered in order; a page's dialogs are dismissed."""

    def __init__(self, url: str) -> None:
        import websocket

        self.ws = websocket.create_connection(url, timeout=60)
        self.n = 0

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        self.n += 1
        mine = self.n
        self.ws.send(json.dumps({"id": mine, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("method") == "Page.javascriptDialogOpening":
                # An alert() or a beforeunload would hold every later call until
                # the socket times out: answer it, without waiting for the reply.
                self.n += 1
                self.ws.send(
                    json.dumps(
                        {
                            "id": self.n,
                            "method": "Page.handleJavaScriptDialog",
                            "params": {"accept": False},
                        }
                    )
                )
            if msg.get("id") == mine:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error'].get('message')}")
                return msg.get("result", {})

    def evaluate(self, expression: str, await_promise: bool = False) -> Any:
        """The value of ``expression`` in the page; a thrown exception is raised here."""
        found = self.call(
            "Runtime.evaluate",
            expression=expression,
            returnByValue=True,
            awaitPromise=await_promise,
        )
        if "exceptionDetails" in found:
            detail = found["exceptionDetails"]
            text = detail.get("exception", {}).get("description") or detail.get("text")
            raise RuntimeError(f"the page refused a script: {text}")
        return found["result"].get("value")

    def close(self) -> None:
        self.ws.close()


def _debugger_url(profile: Path, chrome: subprocess.Popen[bytes]) -> str:
    """The page socket of the Chrome that wrote ``DevToolsActivePort`` in ``profile``.

    The port is chosen by Chrome (``--remote-debugging-port=0``) and read back
    from its profile, so a capture never attaches to another browser that
    happened to hold a guessed port.
    """
    marker = profile / "DevToolsActivePort"
    for _ in range(150):
        if chrome.poll() is not None:
            raise RuntimeError(f"Chrome exited at start (code {chrome.returncode})")
        try:
            port = int(marker.read_text().split()[0])
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2) as r:
                tabs = json.load(r)
            return next(t["webSocketDebuggerUrl"] for t in tabs if t.get("type") == "page")
        except (OSError, StopIteration, ValueError, IndexError, KeyError):
            time.sleep(0.2)
    raise RuntimeError("Chrome did not open its DevTools port")


@contextmanager
def _chrome() -> Iterator[_Tab]:
    """One headless Chrome with a throwaway profile, with its first tab."""
    binary = find_chrome()
    with osh.temporary_folder(prefix="sprezzature-capture") as folder:
        profile = Path(folder)
        chrome = subprocess.Popen(
            [
                binary,
                "--headless=new",
                "--remote-debugging-port=0",
                f"--user-data-dir={profile}",
                "--hide-scrollbars",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        tab: _Tab | None = None
        try:
            tab = _Tab(_debugger_url(profile, chrome))
            tab.call("Page.enable")
            yield tab
        finally:
            if tab is not None:
                tab.close()
            chrome.terminate()
            try:
                chrome.wait(5)
            except subprocess.TimeoutExpired:
                chrome.kill()
                chrome.wait(5)


def _viewport(tab: _Tab, w: int, h: int, mobile: bool) -> None:
    tab.call(
        "Emulation.setDeviceMetricsOverride",
        width=w,
        height=h,
        deviceScaleFactor=1,
        mobile=mobile,
        screenWidth=w,
        screenHeight=h,
    )


def _navigate(tab: _Tab, url: str) -> None:
    """Load ``url`` and wait for it: its load event, its fonts, then :data:`AFTER_LOAD`.

    Waits at most :data:`SETTLE` for the load. A page that cannot be reached
    raises here, rather than handing Chrome's error page to the reading.
    """
    answer = tab.call("Page.navigate", url=url)
    if answer.get("errorText"):
        raise OSError(f"{url}: {answer['errorText']}")
    deadline = time.monotonic() + SETTLE
    while time.monotonic() < deadline and tab.evaluate("document.readyState") != "complete":
        time.sleep(0.2)
    tab.evaluate("document.fonts ? document.fonts.ready.then(() => true) : true", True)
    time.sleep(AFTER_LOAD)


def _png_width(data: bytes) -> int:
    return int.from_bytes(data[16:20], "big")


def _shoot(tab: _Tab, png: Path, boxes_js: str) -> list[dict[str, Any]]:
    """Write the screen to ``png``; return the boxes ``boxes_js`` reads on it, in its pixels.

    A page with no viewport tag lays out wider than a phone (980 CSS pixels)
    and the shot shrinks it to the screen, so the boxes, measured in CSS
    pixels, are scaled to the image they will be read on.
    """
    data = base64.b64decode(tab.call("Page.captureScreenshot", format="png")["data"])
    png.write_bytes(data)
    boxes = json.loads(tab.evaluate(boxes_js))
    scale = _png_width(data) / (tab.evaluate("innerWidth") or 1)
    if abs(scale - 1) > 0.01:
        boxes = [{**b, **{k: b[k] * scale for k in ("x", "y", "w", "h")}} for b in boxes]
    return boxes


def _remote(url: str) -> bool:
    host = urllib.parse.urlsplit(url).hostname or ""
    return url.startswith(("http://", "https://")) and host not in ("localhost", "127.0.0.1", "::1")


def capture(urls: list[str], out: Path, devices: list[str] | None = None) -> list[Capture]:
    """First screens of ``urls`` at each device size, PNGs written under ``out``."""
    out.mkdir(parents=True, exist_ok=True)
    names = devices or list(DEVICES)
    unknown = [d for d in names if d not in DEVICES]
    if unknown:
        raise ValueError(f"unknown device(s): {', '.join(unknown)}; known: {', '.join(DEVICES)}")
    shots: list[Capture] = []
    with _chrome() as tab:
        for i, url in enumerate(urls):
            for name in names:
                if shots and _remote(url):
                    time.sleep(random.uniform(1.5, 4.0))  # paced: one load at a time
                _viewport(tab, *DEVICES[name])
                _navigate(tab, url)
                png = out / f"{i:02d}-{name}.png"
                shots.append(Capture(url, name, png, _shoot(tab, png, BOXES_JS)))
    return shots


def capture_states(
    url: str,
    out: Path,
    size: tuple[int, int],
    states: list[str],
    boxes_js: str = BOXES_JS,
    preload: str = "",
) -> list[Capture]:
    """One page loaded once, shot in several states, each state a script run before its shot.

    A local page that moves (a film composition whose timeline a script seeks)
    is loaded once: the states are moments of one load, not visits.
    ``preload`` runs before the page's own scripts, for what a player would
    have set up first (a HyperFrames composition expects ``window.__timelines``).
    """
    out.mkdir(parents=True, exist_ok=True)
    shots: list[Capture] = []
    with _chrome() as tab:
        _viewport(tab, size[0], size[1], False)
        if preload:
            tab.call("Page.addScriptToEvaluateOnNewDocument", source=preload)
        _navigate(tab, url)
        for i, script in enumerate(states):
            if tab.evaluate(script, True) is False:
                raise RuntimeError(f"state {i} could not be set on {url}")
            time.sleep(0.3)  # one frame for layout and fonts after the state changes
            png = out / f"state-{i:02d}.png"
            shots.append(Capture(url, f"state-{i:02d}", png, _shoot(tab, png, boxes_js)))
    return shots
