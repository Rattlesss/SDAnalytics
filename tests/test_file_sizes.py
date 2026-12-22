"""AGENTS.md: "aim for under 300 lines; 400 is the hard limit". This keeps the hard limit honest.

If it fails, split the file by responsibility (don't raise the limit): one job per file, so a
human reviewer can hold the whole thing in their head.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HARD_LIMIT = 400


def too_long(paths, limit):
    """(path, line count) for every file with more than `limit` lines."""
    counts = [(p, len(p.read_text().splitlines())) for p in paths]
    return [(p, n) for p, n in counts if n > limit]


def test_no_source_or_test_file_is_over_the_hard_limit():
    paths = sorted([*(ROOT / "src").rglob("*.py"), *(ROOT / "tests").glob("*.py")])
    assert paths  # the globs found something, so an empty list can't pass by accident
    assert [(p.name, n) for p, n in too_long(paths, HARD_LIMIT)] == []


def test_the_guard_flags_one_line_over_and_allows_exactly_the_limit(tmp_path):
    exactly, over = tmp_path / "exactly.py", tmp_path / "over.py"
    exactly.write_text("x = 1\n" * 10)
    over.write_text("x = 1\n" * 11)
    assert too_long([exactly, over], 10) == [(over, 11)]


def test_the_limit_is_the_one_written_in_agents_md():
    assert f"{HARD_LIMIT} is the hard limit" in (ROOT / "AGENTS.md").read_text()
