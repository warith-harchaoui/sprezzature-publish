"""
The CLI contract of lot 7 (2026-12-28), held by running the commands.

Standard output carries the result alone; every JSON output is one envelope
``{"ok", "data", "error"}``; a failure from outside the code is one stderr
line (exit 1, or 2 for an audit, a yes/no check); Ctrl-C exits 130; a bug
keeps its traceback; ``--json`` is the one flag that asks for JSON.

No network, no model: the commands read files under ``tmp_path``.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path

import audit_site
import click
import lint_markdown
import pytest
import site_indexes
from click.testing import CliRunner

from sprezzature_publish._tools import TOOLS
from sprezzature_publish.cli import main as front_door

PAGE = (
    '<!doctype html><html lang="en"><head><title>Home</title></head>'
    "<body><h1>Home</h1></body></html>"
)


def test_a_json_command_prints_one_successful_envelope(tmp_path: Path, capsys) -> None:
    (tmp_path / "index.html").write_text(PAGE, encoding="utf-8")
    code = audit_site.main([str(tmp_path), "--json"])
    assert code in (0, 1)  # findings are an answer, not a failure
    envelope = json.loads(capsys.readouterr().out)
    assert envelope["ok"] is True and envelope["error"] is None
    assert isinstance(envelope["data"], list)


@pytest.mark.parametrize("module", [audit_site, lint_markdown])
def test_a_usage_error_under_json_prints_the_failed_envelope(module, capsys) -> None:
    """A mistyped option left stdout empty: the caller parsed nothing."""
    with pytest.raises(SystemExit) as stop:
        module.main(["--nope", "--json"])
    captured = capsys.readouterr()
    assert stop.value.code == 2 and "--nope" in captured.err
    assert json.loads(captured.out)["error"]["type"] == "NoSuchOption"


def test_an_audit_that_cannot_run_fails_with_an_envelope_and_exit_2(tmp_path: Path, capsys) -> None:
    missing = tmp_path / "nowhere"
    assert audit_site.main([str(missing), "--json"]) == 2
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {
        "ok": False,
        "data": None,
        "error": {"type": "FileNotFoundError", "message": f"no such path: {missing}"},
    }
    assert captured.err.strip().splitlines() == [
        f"Error: FileNotFoundError: no such path: {missing}"
    ]


def test_an_anticipated_failure_is_one_line_and_exit_1(
    tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    def disk_gone(*_args: object, **_kwargs: object) -> None:
        raise OSError("disk gone")

    monkeypatch.setattr(site_indexes, "render_robots", disk_gone)
    assert site_indexes.main(["--root", str(tmp_path), "--base-url", "https://e.org"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip().splitlines()[-1] == "Error: OSError: disk gone"


def test_stdout_carries_the_result_and_nothing_else(tmp_path: Path, capsys) -> None:
    """The files written are notes on stderr; a writer prints no result line."""
    (tmp_path / "index.html").write_text(PAGE, encoding="utf-8")
    assert site_indexes.main(["--root", str(tmp_path), "--base-url", "https://e.org"]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "→ Wrote" in captured.err


def test_ctrl_c_exits_130(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupted(*_args: object, **_kwargs: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(lint_markdown, "gather_targets", interrupted)
    with pytest.raises(SystemExit) as stop:
        lint_markdown.main([str(tmp_path), "--json"])
    assert stop.value.code == 130


def test_ctrl_c_through_the_front_door_exits_130(monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupted() -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(front_door.commands["tools"], "callback", interrupted)
    result = CliRunner().invoke(front_door, ["tools"])
    assert result.exit_code == 130


def test_a_bug_keeps_its_traceback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def bug(*_args: object, **_kwargs: object) -> None:
        raise ZeroDivisionError("a bug")

    monkeypatch.setattr(lint_markdown, "gather_targets", bug)
    with pytest.raises(ZeroDivisionError):
        lint_markdown.main([str(tmp_path)])


@pytest.mark.parametrize("module", [audit_site, lint_markdown])
def test_format_json_is_refused_and_names_json(module, tmp_path: Path, capsys) -> None:
    with pytest.raises(SystemExit) as stop:
        module.main([str(tmp_path), "--format", "json"])
    assert stop.value.code == 2
    assert "--json" in capsys.readouterr().err


def _commands() -> list[click.Command]:
    found: list[click.Command] = list(front_door.commands.values())
    for module_name, _summary in TOOLS.values():
        module = importlib.import_module(module_name)
        found += [v for v in vars(module).values() if isinstance(v, click.Command)]
    return found


def test_no_format_option_offers_json() -> None:
    """JSON has one door, --json: no `--format` choice may name it."""
    for command in _commands():
        for param in command.params:
            if "--format" in getattr(param, "opts", []) and isinstance(param.type, click.Choice):
                assert "json" not in param.type.choices, command.name
