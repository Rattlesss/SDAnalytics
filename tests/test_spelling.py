"""The project is written in American English (behavior, color, organize...).

"cancelled" is deliberately kept as is, so it is not in the word list.

Three migrations are skipped, and only those: 004 and 006 are applied history (the runner checksums
every applied migration and refuses a changed one) and 008 has to name the old columns to rename them.
The last test keeps that list honest, so it can't quietly grow.
"""

from __future__ import annotations

import re
from pathlib import Path

from deploy_world import sh

ROOT = Path(__file__).resolve().parent.parent
BRITISH = re.compile(
    r"(?<![a-z])(behaviour|colour|favour|honour|neighbour|labour|licence|centre|analyse|catalogue"
    r"|organis\w+|initialis\w+|recognis\w+|serialis\w+|normalis\w+|optimis\w+|minimis\w+"
    r"|summaris\w+|authoris\w+|customis\w+)[a-z_]*",
    re.IGNORECASE,
)
SUFFIXES = {".py", ".md", ".sh", ".sql", ".yml", ".yaml", ".toml", ".service", ".timer", ".txt"}
HISTORY = {
    "db/migrations/004_bug_fields_and_views.sql",
    "db/migrations/006_dashboard_view.sql",
    "db/migrations/008_rename_behavior_columns.sql",
}


def british_words(text: str) -> list[str]:
    return sorted({m.group(0).lower() for m in BRITISH.finditer(text)})


def project_files(root: Path = ROOT):
    """The files that belong to the project: what git has, or would add (so .gitignore and local
    excludes apply, and tool folders like .venv or .claude are never read)."""
    listed = sh("git", "ls-files", "--cached", "--others", "--exclude-standard", "-z", cwd=root).stdout
    for name in filter(None, listed.split("\0")):
        path = root / name
        if path.suffix in SUFFIXES and path.is_file():
            yield path


def test_no_british_spellings_anywhere_in_the_project():
    files = [
        p
        for p in project_files()
        if p.name != "test_spelling.py" and p.relative_to(ROOT).as_posix() not in HISTORY
    ]
    assert files
    found = {str(p.relative_to(ROOT)): british_words(p.read_text()) for p in files}
    assert {name: words for name, words in found.items() if words} == {}


def test_the_skipped_migrations_are_exactly_the_ones_that_must_name_the_old_columns():
    for name in HISTORY:
        assert british_words((ROOT / name).read_text()), f"{name} no longer needs skipping"
    named = {
        p.relative_to(ROOT).as_posix() for p in (ROOT / "db").rglob("*.sql") if british_words(p.read_text())
    }
    assert named == HISTORY


def test_the_checker_flags_british_words_and_leaves_american_ones():
    assert british_words("Behaviour and the Colours; we organise it") == ["behaviour", "colours", "organise"]
    assert british_words("BUG_COLOUR = 1; def make_colour_map(): pass") == ["colour", "colour_map"]
    assert british_words("expected_behaviour but also actual_behaviour") == ["behaviour"]  # each word once
    assert british_words("behavior, color, organize, canceled, cancelled, license, center") == []


def test_only_files_that_belong_to_the_project_are_checked(tmp_path):
    """What git would commit (tracked, or new and not ignored), never tool folders or ignored files."""
    sh("git", "init", "-q", cwd=tmp_path)
    (tmp_path / ".gitignore").write_text("ignored/\n")
    (tmp_path / ".git" / "info" / "exclude").write_text(".tooling/\n")  # a local-only exclude, like .claude/
    for name in ("kept.py", "new.md", "ignored/a.py", ".tooling/b.py", "image.png"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("a")
    sh("git", "add", "kept.py", cwd=tmp_path)  # tracked; new.md stays untracked but not ignored
    found = {p.relative_to(tmp_path).as_posix() for p in project_files(tmp_path)}
    assert found == {"kept.py", "new.md"}


def test_a_file_deleted_from_disk_but_still_listed_by_git_is_skipped(tmp_path):
    sh("git", "init", "-q", cwd=tmp_path)
    (tmp_path / "gone.py").write_text("a")
    sh("git", "add", "gone.py", cwd=tmp_path)
    (tmp_path / "gone.py").unlink()
    assert list(project_files(tmp_path)) == []
