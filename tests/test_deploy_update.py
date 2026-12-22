"""deploy/update.sh: the server updates itself to the newest release tag on main."""

from __future__ import annotations

import shutil

from deploy_world import git

# --- picking what to deploy -----------------------------------------------------------


def test_deploys_the_newest_release_on_main_after_a_backup(world):
    result = world.update()
    assert result.returncode == 0, result.stderr
    assert world.version() == "v0.6.1"
    calls = world.calls()
    swap = next(i for i, c in enumerate(calls) if "up -d --build" in c)
    assert "backup" in calls[:swap]  # the backup is taken before the server is touched


def test_does_nothing_when_already_current(world):
    world.update()
    world.log.write_text("")
    result = world.update()
    assert result.returncode == 0 and "up to date" in result.stdout
    assert world.calls() == []  # no backup, no rebuild


def test_ignores_tags_that_are_not_on_main_or_not_versions(world):
    world.update()
    assert world.version() == "v0.6.1"  # not v9.9.9 (side branch) and not "nightly"


def test_picks_up_a_later_release(world):
    world.update()
    world.release_on_main("v0.6.2")
    assert world.update().returncode == 0
    assert world.version() == "v0.6.2"


def test_versions_compare_numerically_not_alphabetically(world):
    world.release_on_main("v0.6.10")
    world.release_on_main("v0.6.9")
    world.update()
    assert world.version() == "v0.6.10"


# --- when things go wrong ---------------------------------------------------------------


def test_failed_backup_stops_the_deploy(world):
    result = world.update(UPDATE_BACKUP_CMD="false")
    assert result.returncode != 0 and "backup failed" in result.stderr
    assert world.version() == "v0.6.0"
    assert not any("up -d" in c for c in world.calls())


def test_unhealthy_release_is_rolled_back_and_not_retried(world):
    result = world.update(FAKE_BOT_DOWN_AT="v0.6.1")
    assert result.returncode != 0 and "rolling back" in result.stderr
    assert world.version() == "v0.6.0"
    world.log.write_text("")
    again = world.update(FAKE_BOT_DOWN_AT="v0.6.1")
    assert again.returncode == 0 and "skipping" in again.stdout  # no rebuild loop every few minutes
    assert world.calls() == []


def test_a_newer_release_is_tried_after_a_failed_one(world):
    world.update(FAKE_BOT_DOWN_AT="v0.6.1")
    world.release_on_main("v0.6.2")
    assert world.update().returncode == 0
    assert world.version() == "v0.6.2"


def test_local_edits_on_the_server_stop_the_deploy(world):
    (world.server / "VERSION").write_text("hand edited")
    result = world.update()
    assert result.returncode != 0 and "uncommitted" in result.stderr
    assert world.calls() == []


def test_refuses_to_guess_when_the_current_version_is_unknown(world):
    git(world.server, "checkout", "-q", "--detach", "v0.6.0")
    git(world.server, "tag", "-d", "v0.6.0")
    git(world.server, "tag", "-d", "v0.6.1")
    shutil.rmtree(world.server / ".git" / "refs" / "remotes", ignore_errors=True)
    git(world.server, "checkout", "-q", "--orphan", "lonely")
    git(world.server, "commit", "-q", "--allow-empty", "-m", "x")
    result = world.update()
    assert result.returncode != 0 and "which version" in result.stderr
    assert not any("up -d" in c for c in world.calls())


def test_an_update_that_changes_the_updater_itself_still_finishes(world):
    """The running script is replaced by git halfway through; it must carry on to the end."""
    for name in ("update.sh", "drain.sh"):
        path = world.work / "deploy" / name
        path.write_text(path.read_text().replace("\n", "\n# padding so every later byte moves\n" * 40, 1))
    world.release_on_main("v0.6.2")
    result = world.update()
    assert result.returncode == 0, result.stderr
    assert world.version() == "v0.6.2" and "now running v0.6.2" in result.stdout
