"""A throwaway world for testing deploy/update.sh: a git remote with releases, a server clone,
and a stand-in `docker` that records what it was asked to do. No real Docker or server involved.

The stand-in understands `exec ... bot <command>`: it runs the command against a folder that plays
the part of the bot container's /tmp, so tests can say how many drafts are open.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

FAKE_DOCKER = """#!/usr/bin/env bash
echo "docker $*" >> "$FAKE_LOG"
tmp="$FAKE_BOT_TMP"
case " $* " in
  *" ps "*)
    here="$(git describe --tags --exact-match 2>/dev/null || true)"
    if [[ "$here" != "${FAKE_BOT_DOWN_AT:-none}" ]]; then echo bot; fi ;;
  *" up "*)
    flag=no; [[ -e "$tmp/sdbot-draining" ]] && flag=yes
    echo "SWAP draining=$flag drafts=$(cat "$tmp/sdbot-open-drafts" 2>/dev/null || echo none)" >> "$FAKE_LOG"
    [[ -n "${FAKE_UP_FAIL:-}" ]] && exit 1
    rm -f "$tmp/sdbot-draining" "$tmp/sdbot-open-drafts" ;;  # a fresh container has a fresh /tmp
  *" exec "*)
    [[ -n "${FAKE_BOT_EXEC_FAIL:-}" ]] && exit 1
    args=("$@"); i=0
    while [[ "${args[$i]}" != "bot" ]]; do i=$((i + 1)); done
    cmd=("${args[@]:$((i + 1))}")
    for j in "${!cmd[@]}"; do cmd[$j]="${cmd[$j]/#\\/run\\/sdbot\\//$tmp/}"; done
    counter="$tmp/sdbot-open-drafts"
    if [[ "${cmd[0]}" == cat && "${cmd[1]}" == "$counter" ]]; then
      # FAKE_DRAFTS_SEQUENCE="0 1": each read returns the next value (the last one repeats).
      if [[ -n "${FAKE_DRAFTS_SEQUENCE:-}" ]]; then
        read -r -a seq <<< "$FAKE_DRAFTS_SEQUENCE"
        pos="$(cat "$tmp/.reads" 2>/dev/null || echo 0)"
        (( pos >= ${#seq[@]} )) && pos=$(( ${#seq[@]} - 1 ))
        echo "${seq[$pos]}"; echo $((pos + 1)) > "$tmp/.reads"; exit 0
      fi
      # FAKE_DRAFTS_FINISH_PER_READ=1: one more person finishes every time the count is read.
      if [[ -n "${FAKE_DRAFTS_FINISH_PER_READ:-}" && -f "$counter" ]]; then
        n="$(cat "$counter")"; echo "$n"; echo $(( n > 0 ? n - 1 : 0 )) > "$counter"; exit 0
      fi
    fi
    "${cmd[@]}" ;;
esac
"""


def make_key(directory: Path, name: str) -> Path:
    """A real ed25519 key pair (no passphrase, test only). Fails loudly if ssh-keygen is missing."""
    key = directory / name
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(key)], check=True)
    return key


def allowed_signers_line(key: Path) -> str:
    return f'maintainer namespaces="git" {key.with_suffix(".pub").read_text().strip()}\n'


def signed_tag(cwd, tag, key: Path):
    """Create an annotated tag signed with the SSH key, the way the maintainer does."""
    git(cwd, "-c", "gpg.format=ssh", "-c", f"user.signingkey={key}", "tag", "-s", "-m", tag, tag)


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
    for name in ("common.sh", "drain.sh", "verify.sh", "update.sh"):
        shutil.copy(ROOT / "deploy" / name, work / "deploy" / name)
    (work / "docker-compose.prod.yml").write_text("services: {}\n")
    (work / ".gitignore").write_text(".env\n")

    keys = tmp_path / "keys"
    keys.mkdir()
    maintainer = make_key(keys, "maintainer")
    allowed = keys / "allowed_signers"
    allowed.write_text(allowed_signers_line(maintainer))

    def release(tag, text):
        (work / "VERSION").write_text(text)
        git(work, "add", "-A")
        git(work, "commit", "-q", "-m", text)
        if re.fullmatch(r"v\d+\.\d+\.\d+", tag):
            signed_tag(work, tag, maintainer)
        else:
            git(work, "tag", tag)  # "nightly" is never a release, signed or not

    release("v0.6.0", "0.6.0")
    release("v0.6.1", "0.6.1")
    release("nightly", "not a release")
    git(work, "push", "-q", "origin", "main", "--tags")
    git(work, "checkout", "-q", "-b", "side")  # a tag nobody merged into main
    release("v9.9.9", "unreviewed")
    git(work, "push", "-q", "origin", "side", "--tags")

    git(tmp_path, "clone", "-q", str(origin), str(server))
    git(server, "checkout", "-q", "--detach", "v0.6.0")
    (server / ".env").write_text(
        f"POSTGRES_USER=u\nPOSTGRES_PASSWORD=p\nPOSTGRES_DB=d\nUPDATE_ALLOWED_SIGNERS={allowed}\n"
    )

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(FAKE_DOCKER)
    (bin_dir / "docker").chmod(0o755)
    log = tmp_path / "calls.log"
    log.touch()
    bot_tmp = tmp_path / "bot-tmp"
    bot_tmp.mkdir()
    return SimpleWorld(server, work, bin_dir, log, bot_tmp, maintainer, allowed)


class SimpleWorld:
    def __init__(self, server, work, bin_dir, log, bot_tmp, key, allowed):
        self.server, self.work, self.bin_dir, self.log, self.bot_tmp = server, work, bin_dir, log, bot_tmp
        self.key, self.allowed = key, allowed
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "FAKE_LOG": str(log),
            "FAKE_BOT_TMP": str(bot_tmp),
            "UPDATE_DRAIN_POLL_SECONDS": "0",
            "UPDATE_SETTLE_SECONDS": "0",
            "UPDATE_BACKUP_CMD": f"echo backup >> {log}",
        }

    def update(self, *args, **extra):
        return subprocess.run(
            ["bash", str(self.server / "deploy" / "update.sh"), *args],
            cwd=self.server,
            env={**self.env, **extra},
            capture_output=True,
            text=True,
        )

    def version(self):
        return git(self.server, "describe", "--tags", "--exact-match")

    def calls(self):
        return self.log.read_text().splitlines()

    def release_on_main(self, tag, compose=None):
        git(self.work, "checkout", "-q", "main")
        (self.work / "VERSION").write_text(tag)
        if compose is not None:
            (self.work / "docker-compose.prod.yml").write_text(compose)
        git(self.work, "add", "-A")
        git(self.work, "commit", "-q", "-m", tag)
        signed_tag(self.work, tag, self.key)
        git(self.work, "push", "-q", "origin", "main", "--tags")

    def open_drafts(self, count):
        """Pretend this many /report drafts are open in the bot."""
        (self.bot_tmp / "sdbot-open-drafts").write_text(f"{count}\n")

    def swaps(self):
        return [c for c in self.calls() if c.startswith("SWAP")]

    def draining(self):
        return (self.bot_tmp / "sdbot-draining").exists()
