"""CHANGELOG.md (for GitHub) is generated from CHANGELOG-DISCORD.md (for the bot), so they cannot drift."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from feedback_pipeline import changelog_md as md
from feedback_pipeline.bot import changelog as cl

ROOT = Path(__file__).resolve().parent.parent
DISCORD = ROOT / "CHANGELOG-DISCORD.md"
HUMAN = ROOT / "CHANGELOG.md"

ENTRY = (
    ">>> # Feedback Bot v1.2.3\n-# December 5, 2026 · pre-release\n\n"
    "## Added\n- One `thing`.\n\n## Fixed\n- Two."
)
OLDER = ">>> # Feedback Bot v1.2.2\n-# January 31, 2027\n\n## Removed\n- Three."


def test_an_entry_becomes_a_keep_a_changelog_block():
    assert md.convert_entry(cl.parse(ENTRY)[0].text) == (
        "## [1.2.3] - 2026-12-05\n\n### Added\n- One `thing`.\n\n### Fixed\n- Two."
    )


def test_every_month_converts_and_a_missing_pre_release_note_is_fine():
    names = [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]
    for number, name in enumerate(names, 1):
        text = f">>> # Feedback Bot v1.0.0\n-# {name} 9, 2027\n\n## Added\n- x"
        assert md.convert_entry(text).startswith(f"## [1.0.0] - 2027-{number:02d}-09\n")


def test_a_bad_date_line_is_refused():
    with pytest.raises(cl.ChangelogError):
        md.convert_entry(">>> # Feedback Bot v1.0.0\n-# Smarch 9, 2027\n\n## Added\n- x")


def test_the_whole_file_keeps_the_order_and_starts_with_the_intro():
    text = md.render("INTRO\n\n" + ENTRY + "\n\n" + OLDER + "\n")
    assert text.startswith(md.INTRO)
    assert text.index("## [1.2.3]") < text.index("## [1.2.2]")
    assert text.endswith("- Three.\n")
    assert "\n\n\n" not in text


def test_the_intro_points_to_the_discord_file_and_has_no_discord_syntax():
    assert "CHANGELOG-DISCORD.md" in md.INTRO
    assert ">>>" not in md.INTRO.replace("`>>>`", "") and "-#" not in md.INTRO


def test_the_committed_changelog_is_exactly_what_the_generator_makes():
    assert HUMAN.read_text(encoding="utf-8") == md.render(
        DISCORD.read_text(encoding="utf-8")
    ), "CHANGELOG.md is out of date: run `make changelog`"


def test_both_files_list_the_same_versions_and_bullets_in_the_same_order():
    discord = [
        (e.label, [ln for ln in e.text.splitlines() if ln.startswith("- ")])
        for e in cl.parse(DISCORD.read_text())
    ]
    blocks = re.split(r"(?m)^(?=## \[)", HUMAN.read_text())[1:]
    human = [
        (re.match(r"## \[([\d.]+)\]", b).group(1), [ln for ln in b.splitlines() if ln.startswith("- ")])
        for b in blocks
    ]
    assert human == discord


def test_the_human_file_is_plain_markdown_for_github():
    text = HUMAN.read_text(encoding="utf-8")
    assert not re.search(r"(?m)^(>>>|-#)", text)
    assert text.startswith("# Changelog\n")
    for block in re.split(r"(?m)^(?=## \[)", text)[1:]:
        lines = block.rstrip().splitlines()
        assert re.fullmatch(r"## \[\d+\.\d+\.\d+\] - \d{4}-\d{2}-\d{2}", lines[0]), lines[0]
        sections = [ln for ln in lines if ln.startswith("### ")]
        assert sections and all(s[4:] in ("Added", "Changed", "Fixed", "Removed") for s in sections)
        assert all(ln.startswith(("- ", "### ", "## [")) or not ln for ln in lines)


def test_the_make_target_and_the_docs_know_about_both_files():
    assert "changelog:" in (ROOT / "Makefile").read_text()
    assert "-m feedback_pipeline.changelog_md" in (ROOT / "Makefile").read_text()
    for name in ("AGENTS.md", "README.md", ".github/pull_request_template.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "CHANGELOG-DISCORD.md" in text and "CHANGELOG.md" in text, name


def test_main_writes_the_human_file_next_to_the_discord_file(tmp_path, monkeypatch, capsys):
    (tmp_path / "CHANGELOG-DISCORD.md").write_text("intro\n\n" + ENTRY + "\n", encoding="utf-8")
    monkeypatch.setattr(md, "REPO_ROOT", tmp_path)
    md.main()
    assert (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8") == md.render(ENTRY + "\n")
    assert "CHANGELOG.md" in capsys.readouterr().err


def test_a_closed_beta_entry_converts_like_a_pre_release_one():
    beta = ENTRY.replace("pre-release", "Closed Beta")
    assert md.convert_entry(cl.parse(beta)[0].text) == md.convert_entry(cl.parse(ENTRY)[0].text)
