"""CHANGELOG-DISCORD.md as data: what the bot posts, in what order, and what it refuses to post."""

from __future__ import annotations

import codecs
import logging
from pathlib import Path

import pytest

from feedback_pipeline.bot import changelog as cl

ROOT = Path(__file__).resolve().parent.parent

INTRO = "# Changelog\n\nSome words about versions. A `>>>` in here is not an entry.\n\n"


def entry(version="1.2.3", body="## Added\n- a thing"):
    return f">>> # Feedback Bot v{version}\n-# December 21, 2026 · pre-release\n\n{body}"


def log_of(*entries):
    return INTRO + "\n\n".join(entries) + "\n"


# --- reading the file -------------------------------------------------------------------------


def test_the_real_changelog_parses_and_matches_the_file():
    text = (ROOT / "CHANGELOG-DISCORD.md").read_text()
    found = cl.parse(text)
    assert len(found) == text.count("\n>>> # Feedback Bot v") > 10
    assert [e.version for e in found] == sorted({e.version for e in found}, reverse=True)
    assert all(e.text.startswith(">>> # Feedback Bot v") and len(e.text) <= cl.DISCORD_LIMIT for e in found)
    assert all(e.text == e.text.strip() and "\n\n\n" not in e.text for e in found)


def test_the_intro_is_skipped_and_each_entry_is_exactly_its_own_text():
    first, second = entry("1.2.3"), entry("1.2.2", "## Fixed\n- b")
    found = cl.parse(log_of(first, second))
    assert [e.text for e in found] == [first, second]
    assert [e.label for e in found] == ["1.2.3", "1.2.2"]


def test_a_file_with_no_entries_is_just_empty():
    assert cl.parse(INTRO) == []


@pytest.mark.parametrize(
    "bad, message",
    [
        (">>> # Feedback Bot vX.Y.Z\n-# d\n\n## Added\n- a", "version"),
        (">>> # Feedback Bot v1.2\n-# d\n\n## Added\n- a", "version"),
        (entry("1.2.3", "## Added\n- " + "x" * 2000), "limit"),
    ],
)
def test_a_broken_entry_stops_everything_rather_than_posting_garbage(bad, message):
    with pytest.raises(cl.ChangelogError, match=message):
        cl.parse(log_of(entry("2.0.0"), bad))


def test_the_same_version_twice_is_refused():
    with pytest.raises(cl.ChangelogError, match="twice"):
        cl.parse(log_of(entry("1.2.3"), entry("1.2.3")))


def test_the_limit_is_exact():
    body = "## Added\n- "
    pad = cl.DISCORD_LIMIT - len(entry("1.2.3", body))
    assert len(cl.parse(log_of(entry("1.2.3", body + "x" * pad)))[0].text) == cl.DISCORD_LIMIT
    with pytest.raises(cl.ChangelogError):
        cl.parse(log_of(entry("1.2.3", body + "x" * (pad + 1))))


# --- versions ---------------------------------------------------------------------------------


def test_versions_compare_as_numbers_not_text():
    assert cl.parse_version("0.10.0") > cl.parse_version("0.9.0") > cl.parse_version("0.2.10")
    assert cl.label((0, 6, 9)) == "0.6.9" and cl.parse_version("0.6.9") == (0, 6, 9)


@pytest.mark.parametrize("text", ["", "1.2", "v1.2.3", "1.2.3.4", "a.b.c", "1.2.-3"])
def test_a_malformed_version_is_refused(text):
    with pytest.raises(cl.ChangelogError):
        cl.parse_version(text)


# --- what to post -----------------------------------------------------------------------------

LOG = cl.parse(log_of(entry("0.3.0"), entry("0.2.0"), entry("0.1.0"), entry("0.0.9")))


def labels(entries):
    return [e.label for e in entries]


def test_backfill_is_everything_not_yet_posted_oldest_first():
    assert labels(cl.to_backfill(LOG, set())) == ["0.0.9", "0.1.0", "0.2.0", "0.3.0"]
    assert labels(cl.to_backfill(LOG, {"0.1.0", "0.3.0"})) == ["0.0.9", "0.2.0"]
    assert cl.to_backfill(LOG, {"0.0.9", "0.1.0", "0.2.0", "0.3.0"}) == []


def test_announcing_only_covers_versions_after_the_baseline_oldest_first():
    assert labels(cl.to_announce(LOG, "0.1.0", set())) == ["0.2.0", "0.3.0"]
    assert labels(cl.to_announce(LOG, "0.1.0", {"0.2.0"})) == ["0.3.0"]
    assert cl.to_announce(LOG, "0.3.0", set()) == []  # the version the channel was set up on is not news
    assert cl.to_announce(LOG, "9.9.9", set()) == []


def test_announcing_skips_old_versions_even_if_they_were_never_posted():
    assert "0.0.9" not in labels(cl.to_announce(LOG, "0.0.9", set()))
    assert "0.1.0" in labels(cl.to_announce(LOG, "0.0.9", set()))


def test_the_newest_version_is_the_top_entry_or_none():
    assert cl.newest_label(LOG) == "0.3.0"
    assert cl.newest_label([]) is None


# --- loading, and failing closed ------------------------------------------------------------------


def test_loading_reads_the_real_file_by_default():
    assert cl.load_entries()


def test_a_missing_file_means_no_entries_and_a_log_line(tmp_path, caplog):
    with caplog.at_level(logging.WARNING):
        assert cl.load_entries(tmp_path / "nope.md") == []
    assert [r.getMessage() for r in caplog.records] == ["changelog unavailable: the file could not be read"]


def test_a_broken_file_means_no_entries_and_a_log_line(tmp_path, caplog):
    path = tmp_path / "CHANGELOG-DISCORD.md"
    path.write_text(log_of(entry("1.2.3"), entry("1.2.3")))
    with caplog.at_level(logging.WARNING):
        assert cl.load_entries(path) == []
    assert [r.getMessage() for r in caplog.records] == ["changelog unavailable: version 1.2.3 appears twice"]


def test_the_dockerfile_ships_the_changelog_to_where_the_bot_looks():
    assert "COPY CHANGELOG-DISCORD.md" in (ROOT / "Dockerfile").read_text()
    assert cl.CHANGELOG_PATH == cl.REPO_ROOT / "CHANGELOG-DISCORD.md"
    assert "CHANGELOG" not in (ROOT / ".dockerignore").read_text()


def test_the_file_is_always_read_as_utf8_whatever_the_machines_default(tmp_path, monkeypatch):
    encodings, real_read_text = [], Path.read_text

    def spy(self, *args, **kwargs):
        encodings.append(kwargs.get("encoding"))
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", spy)
    path = tmp_path / "CHANGELOG-DISCORD.md"
    path.write_text(log_of(entry("1.2.3")), encoding="utf-8")  # the date line holds a '·'
    assert cl.load_entries(path)
    assert codecs.lookup(encodings[0]).name == "utf-8"
