"""
The CLI contract of lot 7 (2026-12-28), for what ``os_helper.envelope.Group`` cannot reach.

``os_helper.envelope.Group`` keeps the contract for a command group: one JSON
envelope on stdout, one ``Error:`` line on stderr, exit 130 on Ctrl-C.
One piece stays outside a group, so it lives here: :func:`guard`, the same
failure handling for a lone command run outside its standalone mode
(``main(argv) -> int``), which no group wraps, with :func:`wants_json` to
read the mode off the raw arguments. The ``--format`` type that refuses
``json`` is ``FormatChoice`` in ``scripts/_click.py``, the one copy.

The envelope itself comes from :mod:`os_helper.envelope`, shared by the
whole suite since os-helper 4.4.0; this module only calls its public
:func:`~os_helper.envelope.fail`.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable, Sequence

import click
from os_helper import envelope

logger = logging.getLogger(__name__)


def wants_json(argv: Sequence[str] | None, *, by_default: bool = False) -> bool:
    """True when the raw arguments ask for JSON, or the command always prints it.

    >>> wants_json(["page.html", "--json"])
    True
    """
    return by_default or "--json" in (sys.argv[1:] if argv is None else argv)


def _failed(as_json: bool, kind: str, message: str) -> None:
    """Write the failed envelope on stdout, when JSON was asked for."""
    if as_json:
        envelope.fail(kind, message)


def guard(call: Callable[[], int], *, as_json: bool, failure_exit: int = 1) -> int:
    """Run a lone command's ``call`` under the contract; return its exit code.

    ``call`` runs the command outside click's standalone mode and returns an
    exit code. A failure that comes from outside the code prints one
    ``Error: <type>: <message>`` line on stderr and returns ``failure_exit``
    (2 for a yes/no check, as grep does). Ctrl-C returns 130. A usage error
    keeps its message and its exit 2; under JSON it prints the failed envelope
    too. ``--help`` and any other exception go through untouched.

    >>> guard(lambda: 0, as_json=False)
    0
    """
    try:
        return call()
    # click's Exit and Abort are RuntimeErrors: they pass untouched.
    except (click.exceptions.Exit, click.Abort):
        raise
    except (click.UsageError, SystemExit) as exc:
        # ``_click.run_command`` shows a usage error on stderr, then exits 2.
        usage = exc.__context__ if isinstance(exc, SystemExit) else exc
        if isinstance(usage, click.UsageError):
            _failed(as_json, type(usage).__name__, usage.format_message())
        raise
    except click.ClickException as exc:
        _failed(as_json, type(exc).__name__, exc.format_message())
        exc.show()
        return exc.exit_code
    except KeyboardInterrupt:
        _failed(as_json, "KeyboardInterrupt", "interrupted")
        click.echo("interrupted", err=True)
        return envelope.INTERRUPTED
    except envelope.ANTICIPATED as exc:
        logger.debug("command failed", exc_info=True)
        _failed(as_json, type(exc).__name__, str(exc))
        click.echo(f"Error: {type(exc).__name__}: {exc}", err=True)
        return failure_exit
