"""
``sprezzature-publish`` — the command line over this package's tools.

One front door. Until 2026-10-25 there were two, an argparse one and a click
one kept in step by sharing a table; the click module imported ``TOOLS`` from
the argparse module, so neither could be removed without the other and every
sub-command had to be written twice. The catalogue now lives in
:mod:`sprezzature_publish._tools`, and this is the only parser.

``make-site`` and ``sprezzature-publish`` both land here. The first name is kept because it is what the
skill, the README and years of notes tell people to type; they are two
spellings of one command, not two commands.

Each tool below is also its own console script, which is what a script or a
pre-commit hook should call. This front door is for a person who does not
remember the exact name.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import importlib
import sys

import click

from sprezzature_publish import _envelope
from sprezzature_publish._skill import skill_command
from sprezzature_publish._tools import TOOLS

#: Shown under the command list. Completion is click's, and worth saying out
#: loud: a front door with several tools is exactly where tab completion pays
#: off, and nobody discovers it by guessing.
_EPILOG = """\
Shell completion:

  \b
  eval "$(_SPREZZATURE_PUBLISH_COMPLETE=bash_source sprezzature-publish)"   # bash
  eval "$(_SPREZZATURE_PUBLISH_COMPLETE=zsh_source sprezzature-publish)"    # zsh

Run `sprezzature-publish tools` to see which tools import cleanly on this
machine.

⭐️ on GitHub: https://github.com/warith-harchaoui/sprezzature-publish
"""


@click.group(
    # The tools keep the CLI contract themselves (one envelope, one error
    # line); the group keeps it for what fails before a tool is reached.
    cls=_envelope.Group,
    context_settings={"help_option_names": ["-h", "--help"]},
    epilog=_EPILOG,
    help=(
        "Turn a folder of Markdown into a site somebody can find. Each tool "
        "below is also its own command (sprezzature-publish-lint and so on), "
        "which is what a build script should call."
    ),
)
@click.version_option(None, "-V", "--version", package_name="sprezzature-publish")
def main() -> None:  # pragma: no cover - click dispatches
    """Front door over the thirteen tools this package ships."""


@main.command(name="tools")
def list_tools() -> None:
    """
    List the tools, and say which ones can run here.

    Every dependency is a base dependency, so "unavailable" means a broken
    install, and a reader should learn that here rather than from a
    traceback halfway through a build.
    """
    width = max(len(name) for name in TOOLS)
    for name, (module_name, summary_text) in TOOLS.items():
        try:
            importlib.import_module(f"sprezzature_publish_scripts.{module_name}")
            mark = "ready"
        except ImportError:
            mark = "unavailable"
        # The first sentence ends at a full stop followed by a space; a bare
        # "." would cut robots.txt and ctas.yaml in half.
        summary = summary_text.split(". ")[0].rstrip(".")
        click.echo(f"  {name:<{width}}  {mark:<14}  {summary}.")


def _attach(name: str, module_name: str, summary: str) -> None:
    """Register one tool as a click sub-command.

    Built in a loop rather than written out thirteen times: the catalogue lives
    in one table, and a tool added there appears in both command lines
    without anybody remembering to add it twice.
    """

    @main.command(
        name,
        help=summary,
        context_settings={
            "ignore_unknown_options": True,
            "allow_extra_args": True,
        },
    )
    @click.argument("rest", nargs=-1, type=click.UNPROCESSED)
    def _run(rest: tuple[str, ...], _module: str = module_name, _name: str = name) -> None:
        try:
            module = importlib.import_module(f"sprezzature_publish_scripts.{_module}")
        except ImportError as exc:  # pragma: no cover - dependency guard
            raise SystemExit(
                f"{_name}: its dependencies are base dependencies, so this "
                f"install is broken. Reinstall with: "
                f"pip install 'sprezzature-publish'\n  ({exc})"
            ) from exc

        # The tools read sys.argv themselves — they were commands before they
        # were sub-commands, and they still are.
        saved = sys.argv
        try:
            sys.argv = [f"sprezzature-publish {_name}", *rest]
            raise SystemExit(int(module.main() or 0))
        finally:
            sys.argv = saved


for _tool, (_module_name, _summary) in TOOLS.items():
    _attach(_tool, _module_name, _summary)


# The skill this package ships, one sub-command away: `sprezzature-publish skill --install`.
main.add_command(skill_command)


if __name__ == "__main__":
    main()
