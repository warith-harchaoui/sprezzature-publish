"""
_click: the same command-line conveniences as `_argparse.py`, for scripts
built with Click instead of argparse.

Click is a third-party library for building command-line interfaces: instead
of assembling a parser object by hand, you decorate a plain function with
``@click.command()`` and ``@click.option(...)``, and Click turns the
function's arguments into command-line flags on its own. This module plays
the same role for Click-based scripts that `_argparse.py` plays for
argparse-based ones: every script registers its command through
:func:`sprezzature_command` so all of this project's command-line tools look
and behave the same way, whichever library built them.

Why importing this can fail, and what it says
----------------------------------------------
``click`` is a third-party package and, since 2026-11-01, a base dependency
of every sprezzature package: one ``pip install`` puts the commands on
``PATH`` and the parser they need beside them. An ``ImportError`` here means
a hand-assembled or broken install, and :func:`_missing_click_message` says
so with the one line that repairs it, instead of a bare
``ModuleNotFoundError`` about a package the reader never asked for.

Which version ``-V`` prints
---------------------------
The installed package's own version, read from its metadata, so a release
cannot ship a ``-V`` that names the one before it. ``SKILL_VERSION`` below is
only the fallback for a script run from a bare clone, where no metadata
exists; it was the only source until 2026-11-04, and four repositories were
printing a version they had long left behind.

Why a custom ``Command`` subclass
---------------------------------
Click's default usage line reads ``Usage: prog [OPTIONS] ARGS``, with no
mention of a help flag. This project's test suite checks for the literal
token ``[-h]`` or ``[--help]`` in that line to confirm a script actually
offers a help flag: a check written back when every script used argparse,
which does show it by default. The subclass below injects ``[--help]`` into
Click's usage line too, so that same check still passes now that some
scripts use Click.

This file is duplicated on purpose into every sprezzature-* repository,
one copy each, so a skill stays self-contained and runs on its own:
including from a downloaded zip, with nothing available but Python's
standard library. The copies are meant to stay byte-for-byte identical
apart from ``SKILL_VERSION``, which each repository sets to its own
released version. So edit the canonical copy rather than this one, unless
this is it: ``scripts/sync_helpers.py``, in the sprezzature monorepo,
names the canonical copy, reports the ones that have drifted, and
propagates the change with ``--apply``.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any


def _distribution() -> str:
    """The distribution this copy belongs to, or ``""`` when nothing says.

    Three readings, first match wins. The import name
    (``sprezzature_audio_scripts._click``) and the folder of an installed
    wheel (``sprezzature_audio_scripts/``) both carry it. A script that does
    ``from _click import ...`` from an editable checkout has neither, so the
    last reading is the ``pyproject.toml`` one level up.
    """
    import re
    from pathlib import Path

    here = Path(__file__).resolve()
    for name in ((__package__ or __name__).split(".")[0], here.parent.name):
        if name.endswith("_scripts"):
            return name[: -len("_scripts")].replace("_", "-")
    manifest = here.parent.parent / "pyproject.toml"
    try:
        text = manifest.read_text(encoding="utf-8")
    except OSError:
        return ""
    m = re.search(r'^\[project\][^\[]*?^name\s*=\s*"([^"]+)"', text, re.M | re.S)
    return m.group(1) if m else ""


def _missing_click_message() -> str:
    """What to say when ``click`` is not installed: the install is broken."""
    distribution = _distribution() or "the package"
    return (
        f"This command's parser is built with Click, a base dependency of "
        f"{distribution} that is missing from this environment. Reinstall:\n"
        f"    pip install --force-reinstall {distribution}"
        if _distribution()
        else "This command's parser is built with Click, which is not installed.\n"
        "    pip install click"
    )


try:
    import click
except ImportError as exc:  # pragma: no cover - exercised by a bare install
    raise ImportError(_missing_click_message()) from exc

SKILL_VERSION = "1.11.0"


def _version() -> str:
    """The installed package's version, or :data:`SKILL_VERSION` from a clone."""
    distribution = _distribution()
    if distribution:
        try:
            from importlib.metadata import PackageNotFoundError, version

            return version(distribution)
        except PackageNotFoundError:
            pass
    return SKILL_VERSION


#: Context settings shared by every sprezzature Click command. ``-h`` joins
#: ``--help`` so users get the short form they expect from argparse era
#: tools; ``max_content_width`` keeps long help paragraphs readable on
#: standard 80-column terminals without forcing a hard wrap on wide ones.
CONTEXT_SETTINGS: dict[str, Any] = {
    "help_option_names": ["-h", "--help"],
    "max_content_width": 100,
}


class SprezzatureCommand(click.Command):
    """A :class:`click.Command` that prints ``[--help]`` in the usage line.

    Click's default usage string omits the help flag because it is
    implicit. The sprezzature test suite asserts on its presence as a sanity
    check that every shipped script answers ``-h`` / ``--help``; the
    subclass restores that token without altering any other behaviour.
    """

    def format_usage(self, ctx: click.Context, formatter: click.HelpFormatter) -> None:
        """Write the usage line with an explicit ``[--help]`` token restored."""
        pieces = self.collect_usage_pieces(ctx)
        formatter.write_usage(ctx.command_path, " ".join(["[--help]"] + pieces))


class FormatChoice(click.Choice):
    """``--format`` for the formats that are not JSON; ``json`` names ``--json``.

    The suite's command-line contract (lot 7, 2026-12-28) asks for JSON with
    ``--json`` alone. A script keeps ``--format`` for its other formats and
    takes this type, so that ``--format json`` fails with the flag to use.
    It lives here, not in the package's ``_contract.py``: a script that
    imported its package at module level would close an import cycle, since
    the package re-exports the scripts.
    """

    def convert(self, value: Any, param: click.Parameter | None, ctx: click.Context | None) -> Any:
        """Refuse ``json`` with the flag that replaced it, then convert as a Choice."""
        if isinstance(value, str) and value.lower() == "json":
            self.fail("JSON is asked for with --json, not --format json.", param, ctx)
        return super().convert(value, param, ctx)


def _star_line() -> str:
    """The one-line invitation to star the repository, or ``""`` when unknown."""
    distribution = _distribution()
    if not distribution:
        return ""
    return f"⭐️ on GitHub: https://github.com/warith-harchaoui/{distribution}"


def _with_star(epilog: str | None) -> str | None:
    """``epilog`` followed by a blank line and the star line, as its own paragraph."""
    line = _star_line()
    if not line:
        return epilog
    return f"{epilog.rstrip()}\n\n{line}" if epilog else line


def sprezzature_command(
    name: str,
    *,
    help: str,
    epilog: str | None = None,
) -> Callable[[Callable[..., Any]], click.Command]:
    """Return a decorator that builds a sprezzature-flavoured Click command.

    Parameters
    ----------
    name : str
        Program name shown in ``--help`` (e.g. ``"sprezzature-publish-meta"``).
        Mirrors the ``prog=`` kwarg the argparse factory took.
    help : str
        One-paragraph description shown above the options table.
    epilog : str or None, optional
        Text shown below the options table, usually usage examples.

    Returns
    -------
    Callable
        Decorator that wraps the target function as a :class:`SprezzatureCommand`
        with a ``-V`` / ``--version`` option emitting the installed package version (:func:`_version`).
    """

    def decorator(func: Callable[..., Any]) -> click.Command:
        """Wrap ``func`` as a :class:`SprezzatureCommand` with a ``-V`` / ``--version`` flag."""
        cmd = click.command(
            name=name,
            cls=SprezzatureCommand,
            help=help,
            epilog=_with_star(epilog),
            context_settings=CONTEXT_SETTINGS,
        )(func)
        # Version flag mirrors the argparse-era ``-V`` / ``--version`` pair
        # and the ``%(prog)s 0.2.0`` payload so test_cli_help keeps passing.
        cmd = click.version_option(
            _version(),
            "-V",
            "--version",
            prog_name=name,
        )(cmd)
        # Stash the canonical prog name so :func:`run_command` can pass it
        # to Click's ``main(prog_name=...)``; otherwise the usage line
        # shows the raw script filename (``meta_from_ollama.py``) instead
        # of the kebab-cased name the user sees in docs.
        cmd._sprezzature_prog_name = name  # type: ignore[attr-defined]
        return cmd

    return decorator


def run_command(cmd: click.Command, argv: Sequence[str] | None = None) -> int:
    """Invoke a sprezzature Click command and return its integer exit code.

    Bridges the argparse-era contract (``main(argv=None) -> int``) to
    Click's standalone-mode default of exiting via :class:`SystemExit`.

    The helper:

    * lets the command body return an explicit ``int`` (success: ``0``,
      handled failure: ``1`` / ``2``) which is forwarded unchanged;
    * converts Click's :class:`~click.exceptions.UsageError` and the
      ``--help`` / ``--version`` ``Exit`` events into the conventional
      :class:`SystemExit` the argparse parsers used to raise, so the
      pre-existing tests that wrap ``main()`` in
      ``pytest.raises(SystemExit)`` keep working;
    * prints any other :class:`click.ClickException` the body raises as one
      ``Error:`` line on stderr and returns its ``exit_code``, rather than
      let a traceback reach the user.

    Parameters
    ----------
    cmd : click.Command
        A command built via :func:`sprezzature_command`.
    argv : sequence of str or None, optional
        Argument vector excluding ``argv[0]``. ``None`` means
        ``sys.argv[1:]`` (Click's default).

    Returns
    -------
    int
        Process exit code returned by the command body, ``0`` when the
        body returned ``None``, or the ``exit_code`` of a
        :class:`click.ClickException` the body raised.
    """
    prog_name: str | None = getattr(cmd, "_sprezzature_prog_name", None)
    try:
        result = cmd.main(args=argv, prog_name=prog_name, standalone_mode=False)
    except click.exceptions.UsageError as exc:
        # Mirror argparse's behaviour: print the usage error to stderr and
        # raise ``SystemExit(2)`` so callers (and tests) see a familiar
        # exit signal.
        exc.show()
        raise SystemExit(2) from None
    except click.ClickException as exc:
        # Any other anticipated failure a body raises (BadParameter outside
        # parsing, FileError, a plain ClickException): one ``Error:`` line
        # on stderr and its own exit code, as standalone mode would do.
        exc.show()
        return exc.exit_code
    except click.exceptions.Abort:
        # Ctrl-C inside a prompt; map to the conventional 130 exit.
        raise SystemExit(130) from None
    except click.exceptions.Exit as exc:
        # --help and --version raise this with code 0 in non-standalone
        # mode. Propagate as SystemExit so the test harness sees it.
        raise SystemExit(exc.exit_code) from None
    if result is None:
        return 0
    if isinstance(result, int):
        return result
    # Defensive default: anything else is treated as success.
    return 0
