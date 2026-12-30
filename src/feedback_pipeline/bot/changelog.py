"""CHANGELOG-DISCORD.md as data: each release entry is already a ready-to-paste Discord post.

The file ships inside the image, so the bot knows which version it is running by what is at the top.
Anything that doesn't parse stops everything (nothing is posted), because posting garbage in a
public channel is worse than staying quiet. tests/test_changelog.py keeps the real file valid.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from ..migrate import REPO_ROOT

log = logging.getLogger("feedback_bot")

CHANGELOG_PATH = REPO_ROOT / "CHANGELOG-DISCORD.md"
DISCORD_LIMIT = 2000  # characters in one Discord message
PREFIX = ">>> # Feedback Bot v"
_ENTRY_START = re.compile(r"(?m)^(?=" + re.escape(PREFIX) + ")")
_VERSION = re.compile(r"([0-9]+)\.([0-9]+)\.([0-9]+)")

Version = tuple[int, int, int]


class ChangelogError(ValueError):
    """The changelog can't be trusted enough to post."""


def parse_version(text: str) -> Version:
    found = _VERSION.fullmatch(text)
    if not found:
        raise ChangelogError(f"not a version number: {text!r}")
    major, minor, patch = (int(part) for part in found.groups())
    return major, minor, patch


def label(version: Version) -> str:
    return ".".join(str(part) for part in version)


@dataclass(frozen=True)
class Entry:
    version: Version
    text: str  # exactly what gets posted

    @property
    def label(self) -> str:
        return label(self.version)


def parse(text: str) -> list[Entry]:
    """Every entry in the file, in file order (newest first). Raises ChangelogError if any is bad."""
    entries: list[Entry] = []
    for part in _ENTRY_START.split(text):
        if not part.startswith(PREFIX):
            continue  # the introduction above the first entry
        body = part.strip()
        version = parse_version(body.splitlines()[0][len(PREFIX) :].strip())
        entry = Entry(version, body)
        if any(known.version == version for known in entries):
            raise ChangelogError(f"version {entry.label} appears twice")
        if len(body) > DISCORD_LIMIT:
            raise ChangelogError(
                f"version {entry.label} is {len(body)} characters, over the {DISCORD_LIMIT} limit"
            )
        entries.append(entry)
    return entries


def load_entries(path: Path | None = None) -> list[Entry]:
    """The entries in the shipped file, or none (and a log line) if it can't be read or trusted."""
    try:
        return parse((path or CHANGELOG_PATH).read_text(encoding="utf-8"))
    except OSError:
        log.warning("changelog unavailable: the file could not be read")
    except ChangelogError as problem:
        log.warning("changelog unavailable: %s", problem)
    return []


def newest_label(entries: list[Entry]) -> str | None:
    return max(entries, key=lambda e: e.version).label if entries else None


def to_backfill(entries: list[Entry], posted: set[str]) -> list[Entry]:
    """Every entry the channel hasn't had yet, oldest first."""
    return sorted((e for e in entries if e.label not in posted), key=lambda e: e.version)


def to_announce(entries: list[Entry], after: str, posted: set[str]) -> list[Entry]:
    """New releases only: newer than where the channel was set up, and not posted yet, oldest first."""
    start = parse_version(after)
    return [e for e in to_backfill(entries, posted) if e.version > start]
