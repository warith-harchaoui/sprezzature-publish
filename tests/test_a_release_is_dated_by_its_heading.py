"""
A release is dated by the date its heading gives it, and only by a real one.

Defect class from the audit of 2026-12-10: the last date anywhere on the
heading line was taken, so a title mentioning "deprecated on 2024-01-15"
dated a 2026 release to 2024; and an impossible "2026-13-45" was accepted,
became the feed's <updated> and sorted as the newest entry.
"""

from __future__ import annotations

from pathlib import Path

import changelog_feed


def _dates(tmp_path: Path, body: str) -> list[str]:
    path = tmp_path / "CHANGELOG.md"
    path.write_text(body, encoding="utf-8")
    return [e.date_iso for e in changelog_feed.parse_changelog(path, "pkg")]


def test_a_date_in_the_title_is_not_the_release_date(tmp_path: Path) -> None:
    body = "# Changelog\n\n## [1.2.0] - 2026-11-03: drop the shim deprecated on 2024-01-15\n\n- x\n"
    assert _dates(tmp_path, body) == ["2026-11-03"]


def test_a_range_still_takes_its_later_date(tmp_path: Path) -> None:
    body = "# Changelog\n\n## [1.2.0] - 2026-11-01 → 2026-11-03: work\n\n- x\n"
    assert _dates(tmp_path, body) == ["2026-11-03"]


def test_an_impossible_date_is_no_date(tmp_path: Path) -> None:
    body = "# Changelog\n\n## [9.9.9] - 2026-13-45\n\n- x\n\n## [1.0.0] - 2026-01-02\n\n- y\n"
    assert _dates(tmp_path, body) == ["2026-01-02"]
