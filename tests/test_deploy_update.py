"""deploy/update.sh: the server updates itself to the newest release tag on main.

Runs the real script against a throwaway git remote, with a stand-in `docker`
that records what it was asked to do. No real Docker, network or server involved.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

FAKE_DOCKER = """#!/usr/bin/env bash
echo "docker $*" >> "$FAKE_LOG"
case " $* " in
  *" ps "*)
    here="$(git describe --tags --exact-match 2>/dev/null || true)"
    if [[ "$here" != "${FAKE_BOT_DOWN_AT:-none}" ]]; then echo bot; fi ;;
esac
"""


def sh(*args, cwd, env=None, check=True):
    return subprocess.run(args, cwd=cwd, env=env, check=check, capture_output=True, text=True)


def git(cwd, *args):
    return sh("git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args, cwd=cwd).stdout.strip()


@pytest.fixture
def world(tmp_path):
    """A remote with releases v0.6.0 and v0.6.1 on main, a tag on a side branch, and a
    server clone sitting on v0.6.0."""
    origin, work, server = tmp_path / "origin.git", tmp_path / "work", tmp_path / "server"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(work))
    (work / "deploy").mkdir()
    for name in ("common.sh", "update.sh"):
        shutil.copy(ROOT / "deploy" / name, work / "deploy" / name)
    (work / "docker-compose.prod.yml").write_text("services: {}\n")
    (work / ".gitignore").write_text(".env\n")

    def release(tag, text):
        (work / "VERSION").write_text(text)
        git(work, "add", "-A")
        git(work, "commit", "-q", "-m", text)
        git(work, "tag", tag)

    release("v0.6.0", "0.6.0")
    release("v0.6.1", "0.6.1")
    release("nightly", "not a release")
    git(work, "push", "-q", "origin", "main", "--tags")
    git(work, "checkout", "-q", "-b", "side")  # a tag nobody merged into main
    release("v9.9.9", "unreviewed")
    git(work, "push", "-q", "origin", "side", "--tags")

    git(tmp_path, "clone", "-q", str(origin), str(server))
    git(server, "checkout", "-q", "--detach", "v0.6.0")
    (server / ".env").write_text("POSTGRES_USER=u\nPOSTGRES_PASSWORD=p\nPOSTGRES_DB=d\n")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(FAKE_DOCKER)
    (bin_dir / "docker").chmod(0o755)
    log = tmp_path / "calls.log"
    log.touch()
    return SimpleWorld(server, work, bin_dir, log)


class SimpleWorld:
    def __init__(self, server, work, bin_dir, log):
        self.server, self.work, self.bin_dir, self.log = server, work, bin_dir, log
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "FAKE_LOG": str(log),
            "UPDATE_SETTLE_SECONDS": "0",
            "UPDATE_BACKUP_CMD": f"echo backup >> {log}",
        }

    def update(self, **extra):
        return subprocess.run(
            ["bash", str(self.server / "deploy" / "update.sh")],
            cwd=self.server,
            env={**self.env, **extra},
            capture_output=True,
            text=True,
        )

    def version(self):
        return git(self.server, "describe", "--tags", "--exact-match")

    def calls(self):
        return self.log.read_text().splitlines()

    def release_on_main(self, tag):
        git(self.work, "checkout", "-q", "main")
        (self.work / "VERSION").write_text(tag)
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", tag)
        git(self.work, "tag", tag)
        git(self.work, "push", "-q", "origin", "main", "--tags")


# --- picking what to deploy -----------------------------------------------------------


def test_deploys_the_newest_release_on_main_after_a_backup(world):
    result = world.update()
    assert result.returncode == 0, result.stderr
    assert world.version() == "v0.6.1"
    calls = world.calls()
    assert calls[0] == "backup"  # backup comes first
    assert any("up -d --build" in c for c in calls)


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
