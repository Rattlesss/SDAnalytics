"""deploy/update.sh waits for a quiet moment, so nobody loses a half-written report.

The bot says how many /report drafts are open (see test_maintenance.py). The updater:
  - only deploys inside the quiet hours in .env (UPDATE_WINDOW_UTC), if any are set;
  - waits until no drafts are open, and tries again at its next run if some are;
  - closes the door on NEW drafts for the few seconds around the swap;
  - after a long wait (default 3 hours) updates anyway, because a fix must not wait forever;
  - never leaves the bot turning people away.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from deploy_world import ROOT

# --- the deploy window ----------------------------------------------------------------------


def set_window(world, value):
    with (world.server / ".env").open("a") as env:
        env.write(f"UPDATE_WINDOW_UTC={value}\n")


@pytest.mark.parametrize(
    "window, clock, deploys",
    [
        ("03:00-05:00", "03:00", True),  # the start is inside
        ("03:00-05:00", "04:59", True),
        ("03:00-05:00", "05:00", False),  # the end is outside
        ("03:00-05:00", "02:59", False),
        ("03:00-05:00", "12:00", False),
        ("22:00-02:00", "23:30", True),  # a window that crosses midnight
        ("22:00-02:00", "00:00", True),
        ("22:00-02:00", "01:59", True),
        ("22:00-02:00", "02:00", False),
        ("22:00-02:00", "12:00", False),
        ("22:00-02:00", "21:59", False),
    ],
)
def test_deploys_only_inside_the_window(world, window, clock, deploys):
    set_window(world, window)
    result = world.update(UPDATE_CLOCK_UTC=clock)
    assert result.returncode == 0, result.stderr
    assert (world.version() == "v0.6.1") is deploys
    if not deploys:
        assert "deploy window" in result.stdout
        assert world.calls() == []  # no backup, no rebuild, no questions asked of the bot


def test_no_window_means_any_time(world):
    assert world.update(UPDATE_CLOCK_UTC="12:34").returncode == 0
    assert world.version() == "v0.6.1"


@pytest.mark.parametrize(
    "bad",
    [
        "banana",
        "3:00-4:00",
        "25:00-26:00",
        "24:00-05:00",  # hour 24 doesn't exist
        "03:60-05:00",  # neither does minute 60 (the start of the window)
        "03:00-05:60",  # ...or at the end of it
        "03:00-03:00",  # an empty window is surely a mistake
        "03:00",
        "03:00-",
        "-05:00",
        "0300-0500",
        "03:00 - 05:00",
        "03:00-05:00-07:00",
        '"03:00-05:00"',  # quotes copied into .env
    ],
)
def test_a_mistyped_window_stops_the_update_instead_of_guessing(world, bad):
    set_window(world, bad)
    result = world.update(UPDATE_CLOCK_UTC="03:30")
    assert result.returncode != 0 and "UPDATE_WINDOW_UTC" in result.stderr
    assert world.version() == "v0.6.0" and world.calls() == []


def test_now_ignores_the_window(world):
    set_window(world, "03:00-05:00")
    assert world.update("--now", UPDATE_CLOCK_UTC="12:00").returncode == 0
    assert world.version() == "v0.6.1"


def test_an_unknown_option_is_refused(world):
    result = world.update("--bogus")
    assert result.returncode != 0 and "usage" in result.stderr.lower() and world.calls() == []


# --- waiting for a quiet moment ---------------------------------------------------------------


def test_an_empty_bot_is_swapped_with_the_door_closed(world):
    world.open_drafts(0)
    assert world.update().returncode == 0
    assert world.version() == "v0.6.1"
    assert world.swaps() == ["SWAP draining=yes drafts=0"]  # flag up, nobody mid-report


def test_open_drafts_postpone_the_update_without_touching_anything(world):
    world.open_drafts(2)
    result = world.update()
    assert result.returncode == 0, result.stderr  # not an error: it simply tries again later
    assert "2 /report draft(s) are open" in result.stdout
    assert world.version() == "v0.6.0"
    # It only asked the bot a question: no backup, no rebuild, nothing swapped.
    assert not any(c == "backup" or "up -d" in c or c.startswith("SWAP") for c in world.calls())
    assert world.draining() is False  # nobody was turned away


def test_it_deploys_once_the_drafts_are_gone(world):
    world.open_drafts(3)
    world.update()
    world.open_drafts(0)
    assert world.update().returncode == 0
    assert world.version() == "v0.6.1"
    assert not (world.server / ".git" / "sdanalytics-deferred").exists()  # the waiting clock is reset


def test_someone_starting_a_draft_during_the_backup_postpones_it(world):
    # Quiet when asked first, busy when asked again just before the swap.
    result = world.update(FAKE_DRAFTS_SEQUENCE="0 1")
    assert result.returncode == 0, result.stderr
    assert world.version() == "v0.6.0"  # nothing was swapped
    assert world.swaps() == []
    assert world.draining() is False  # and the door is open again
    assert "backup" in world.calls()  # the one wasted step, harmless


def test_a_bot_that_cannot_be_asked_does_not_block_updates(world):
    # Older bots don't report a count, and a stopped bot has no drafts to protect.
    assert world.update(FAKE_BOT_EXEC_FAIL="1").returncode == 0
    assert world.version() == "v0.6.1"


def test_a_garbled_count_is_treated_as_unknown_not_as_busy(world):
    (world.bot_tmp / "sdbot-open-drafts").write_text("lots\n")
    assert world.update().returncode == 0
    assert world.version() == "v0.6.1"


# --- not waiting forever ----------------------------------------------------------------------


def test_after_waiting_too_long_it_updates_anyway(world):
    world.open_drafts(2)
    long_ago = int(time.time()) - 4 * 3600
    (world.server / ".git" / "sdanalytics-deferred").write_text(f"{long_ago}\n")
    result = world.update(UPDATE_DRAIN_GRACE_SECONDS="0")
    assert result.returncode == 0, result.stderr
    assert "updating anyway" in result.stdout
    assert world.version() == "v0.6.1"
    assert world.swaps() == ["SWAP draining=yes drafts=2"]  # door closed, then swapped


def test_a_recent_wait_is_not_yet_too_long(world):
    world.open_drafts(2)
    world.update()  # starts the clock
    assert world.update().returncode == 0
    assert world.version() == "v0.6.0"


def test_when_forced_it_gives_people_a_moment_to_finish(world):
    world.open_drafts(3)
    result = world.update("--now", FAKE_DRAFTS_FINISH_PER_READ="1", UPDATE_DRAIN_GRACE_SECONDS="30")
    assert result.returncode == 0, result.stderr
    assert world.version() == "v0.6.1"
    assert world.swaps() == ["SWAP draining=yes drafts=0"]  # they finished first


def test_when_forced_and_nobody_finishes_it_still_updates(world):
    world.open_drafts(5)
    result = world.update("--now", UPDATE_DRAIN_GRACE_SECONDS="0")
    assert result.returncode == 0, result.stderr
    assert world.version() == "v0.6.1" and world.swaps() == ["SWAP draining=yes drafts=5"]


# --- never leave the bot turning people away ---------------------------------------------------


def test_the_door_reopens_if_the_swap_fails(world):
    result = world.update(FAKE_UP_FAIL="1")
    assert result.returncode != 0
    assert world.draining() is False


def test_the_door_reopens_after_a_rollback(world):
    world.update(FAKE_BOT_DOWN_AT="v0.6.1")
    assert world.version() == "v0.6.0"
    assert world.draining() is False


def test_the_door_reopens_when_the_update_is_postponed(world):
    world.update(FAKE_DRAFTS_SEQUENCE="0 1")
    assert world.draining() is False


# --- the files and settings agree --------------------------------------------------------------


def test_the_window_setting_is_documented_where_people_look():
    assert "UPDATE_WINDOW_UTC" in (ROOT / ".env.example").read_text()
    deploy = (ROOT / "DEPLOY.md").read_text()
    assert "UPDATE_WINDOW_UTC" in deploy and "update.sh --now" in deploy


def test_the_scripts_stay_small_enough_to_read():
    for name in ("update.sh", "drain.sh", "verify.sh"):
        assert len((Path(ROOT) / "deploy" / name).read_text().splitlines()) < 160, name
