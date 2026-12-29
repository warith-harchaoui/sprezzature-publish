"""
The CLI contract of lot 7 (2026-12-28), for what ``_envelope.Group`` cannot reach.

``_envelope.Group`` keeps the contract for a command group: one JSON
envelope on stdout, one ``Error:`` line on stderr, exit 130 on Ctrl-C.
Two pieces stay outside a group, so they live here:

* :class:`FormatChoice`, a ``--format`` choice that refuses ``json`` with a
  message naming ``--json``, the one flag that asks for JSON;
* :func:`guard`, the same failure handling for a lone command run outside
  its standalone mode (``main(argv) -> int``), which no group wraps, with
  :func:`wants_json` to read the mode off the raw arguments.

``_envelope.py`` is copied byte for byte into every brick and is not edited
here; this module only reuses its writer.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable, Sequence
from typing import Any

import click

from . import _envelope

logger = logging.getLogger(__name__)


class FormatChoice(click.Choice):
    """A ``--format`` choice where ``json`` is refused in favour of ``--json``.

    >>> FormatChoice(["text"]).convert("text", None, None)
    'text'
    """

    def convert(self, value: Any, param: click.Parameter | None, ctx: click.Context | None) -> Any:
        """Refuse ``json`` with a message that names ``--json``, else defer to click."""
        if value == "json":
            self.fail("JSON output is asked with --json, not --format json.", param, ctx)
        return super().convert(value, param, ctx)


def wants_json(argv: Sequence[str] | None, *, by_default: bool = False) -> bool:
    """True when the raw arguments ask for JSON, or the command always prints it.

    >>> wants_json(["page.html", "--json"])
    True
    """
    return by_default or "--json" in (sys.argv[1:] if argv is None else argv)


def _failed(as_json: bool, kind: str, message: str) -> None:
    """Write the failed envelope on stdout, when JSON was asked for."""
    if as_json:
        _envelope._write({"ok": False, "data": None, "error": {"type": kind, "message": message}})


def guard(call: Callable[[], int], *, as_json: bool, failure_exit: int = 1) -> int:
    """Run a lone command's ``call`` under the contract; return its exit code.

    ``call`` runs the command outside click's standalone mode and returns an
    exit code. A failure that comes from outside the code prints one
    ``Error: <type>: <message>`` line on stderr and returns ``failure_exit``
    (2 for a yes/no check, as grep does). Ctrl-C returns 130. Usage errors,
    ``--help`` and any other exception go through untouched.

    >>> guard(lambda: 0, as_json=False)
    0
    """
    try:
        return call()
    # click's Exit and Abort are RuntimeErrors; a usage error is the
    # caller's to show. All three pass untouched.
    except (click.exceptions.UsageError, click.exceptions.Exit, click.Abort):
        raise
    except click.ClickException as exc:
        _failed(as_json, type(exc).__name__, exc.format_message())
        exc.show()
        return exc.exit_code
    except KeyboardInterrupt:
        _failed(as_json, "KeyboardInterrupt", "interrupted")
        click.echo("interrupted", err=True)
        return _envelope.INTERRUPTED
    except _envelope.ANTICIPATED as exc:
        logger.debug("command failed", exc_info=True)
        _failed(as_json, type(exc).__name__, str(exc))
        click.echo(f"Error: {type(exc).__name__}: {exc}", err=True)
        return failure_exit
