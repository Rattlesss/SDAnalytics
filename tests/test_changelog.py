"""CHANGELOG-DISCORD.md is read by staff and pasted into Discord, so every entry must be ready to paste.

An entry looks like this (the `>>>` quotes everything after it in Discord):

    >>> # Feedback Bot v0.6.8
    -# December 21, 2026 · Closed Beta

    ## Changed
    - One bullet per line.

The "no security items" rule (AGENTS.md) is enforced here, so it doesn't depend on anyone remembering it.
"""

from __future__ import annotations

import re
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG-DISCORD.md"
DISCORD_MESSAGE_LIMIT = 2000
SECTIONS = ("Added", "Changed", "Fixed", "Removed")
FORBIDDEN = ("secur", "vulnerab", "cve", "exploit", "encrypt", "firewall", "audit", "harden", "advisory")
START = ">>> # Feedback Bot v"
HEADER = re.compile(r">>> # Feedback Bot v(\d+)\.(\d+)\.(\d+)")
DATE = re.compile(
    r"-# (January|February|March|April|May|June|July|August|September|October|November|December)"
    r" \d{1,2}, \d{4}( · (pre-release|Closed Beta))?"
)


def entries(text: str) -> list[str]:
    """Each entry, from its `>>>` line to just before the next one."""
    parts = re.split(r"(?m)^(?=>>> # )", text)
    return [part.rstrip() for part in parts if part.startswith(">>>")]


def problems(entry: str) -> list[str]:
    """Everything wrong with one entry, in plain words (empty means ready to paste)."""
    lines = entry.splitlines()
    found = []
    if not HEADER.fullmatch(lines[0]):
        found.append("first line must be '>>> # Feedback Bot vX.Y.Z'")
    if len(lines) < 2 or not DATE.fullmatch(lines[1]):
        found.append("second line must be '-# Month D, YYYY' (and may end ' · Closed Beta')")
    if len(entry) > DISCORD_MESSAGE_LIMIT:
        found.append(f"{len(entry)} characters is over Discord's {DISCORD_MESSAGE_LIMIT} limit")
    body = [line for line in lines[2:] if line.strip()]
    if not any(line.startswith("## ") for line in body):
        found.append("needs at least one section")
    section_bullets = 0
    for line in body:
        if line.startswith("## "):
            if section_bullets == 0 and found.count("empty section") == 0 and line != body[0]:
                found.append("empty section")
            if line[3:] not in SECTIONS:
                found.append(f"unknown section '{line[3:]}'")
            section_bullets = 0
        elif line.startswith("- "):
            section_bullets += 1
        else:
            found.append(f"not a bullet or section (wrapped line?): {line[:40]}")
    if body and body[-1].startswith("## "):
        found.append("empty section")
    lowered = entry.lower()
    found += [f"mentions '{word}'" for word in FORBIDDEN if word in lowered]
    return found


def versions(text: str) -> list[tuple[int, int, int]]:
    return [tuple(int(n) for n in HEADER.match(e.splitlines()[0]).groups()) for e in entries(text)]


def test_every_entry_is_ready_to_paste_into_discord():
    text = CHANGELOG.read_text()
    assert entries(text)
    assert {i + 1: problems(e) for i, e in enumerate(entries(text)) if problems(e)} == {}


def test_versions_are_unique_and_newest_first():
    found = versions(CHANGELOG.read_text())
    assert found == sorted(set(found), reverse=True)


def test_nothing_is_left_in_the_old_heading_style():
    assert not re.search(r"(?m)^## \d+\.\d+\.\d+", CHANGELOG.read_text())


GOOD = ">>> # Feedback Bot v1.2.3\n-# December 21, 2026\n\n## Added\n- One thing"


def test_the_checker_accepts_a_good_entry_and_each_stage_note():
    assert problems(GOOD) == []
    for stage in ("pre-release", "Closed Beta"):
        note = f"-# December 21, 2026 · {stage}"
        assert problems(GOOD.replace("-# December 21, 2026", note)) == []
    odd = "-# December 21, 2026 · Open Beta"
    assert problems(GOOD.replace("-# December 21, 2026", odd)) != []


def test_the_checker_catches_each_kind_of_mistake():
    bad = {
        "first line": GOOD.replace("# Feedback Bot v1.2.3", "# Bot 1.2"),
        "second line": GOOD.replace("-# December 21, 2026", "December 21"),
        "section": GOOD.replace("## Added", "## Improved"),
        "needs at least one section": ">>> # Feedback Bot v1.2.3\n-# December 21, 2026\n- loose",
        "wrapped line": GOOD + "\n  continued here",
        "empty section": GOOD + "\n\n## Fixed",
        "empty section ": GOOD.replace("- One thing", "\n## Fixed\n- Two"),
        "limit": GOOD + "\n- " + "x" * 2000,
        "mentions 'firewall'": GOOD.replace("One thing", "A Firewall rule"),
        "mentions 'security'": GOOD.replace("One thing", "Security fix"),
    }
    for name, entry in bad.items():
        assert problems(entry), name
    assert any("limit" in p for p in problems(bad["limit"]))
    assert "mentions 'encrypt'" in problems(GOOD.replace("One thing", "Encrypted backups"))
