"""
A page fetched for its meta tags keeps its letters, and a failed fetch says so.

Defect class from the audit of 2026-12-10: ``meta_from_ollama.fetch_url``
decoded every response as UTF-8 and dropped the rest, so a Latin-1 "Café
crème" reached the model as "Caf crme"; it read the body whole, and a 404
ended in a traceback. A local server on 127.0.0.1 stands in for the web.
"""

from __future__ import annotations

import http.server
import threading
from collections.abc import Iterator

import click
import meta_from_ollama
import pytest

BODY = "<html><body><p>Café crème brûlée.</p></body></html>".encode("latin-1")


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 - the stdlib's name
        if self.path == "/latin1":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=iso-8859-1")
            self.end_headers()
            self.wfile.write(BODY)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def origin() -> Iterator[str]:
    server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_the_declared_charset_is_honoured(origin: str) -> None:
    assert "Café crème brûlée." in meta_from_ollama.fetch_url(f"{origin}/latin1")


def test_a_404_is_a_message_not_a_traceback(origin: str) -> None:
    with pytest.raises(click.ClickException, match="HTTP 404"):
        meta_from_ollama.fetch_url(f"{origin}/missing")
