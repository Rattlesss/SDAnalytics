"""The systemd units must give their scripts the same PATH the backup job relies on.

`oci` (the cloud provider CLI) is installed with pipx into ~/.local/bin, which systemd's default PATH
doesn't include. Any unit that ends up running backup.sh needs that directory, or the backup
fails with "oci: command not found". The updater runs a backup first, so it counts too.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

UNITS = Path(__file__).resolve().parent.parent / "deploy" / "systemd"
RUNS_BACKUP = ("backup.sh", "update.sh")  # update.sh takes a backup before every deploy


def services_that_back_up() -> list[Path]:
    return [
        p
        for p in sorted(UNITS.glob("*.service"))
        if any(f"/deploy/{script}" in p.read_text() for script in RUNS_BACKUP)
    ]


def test_both_backup_paths_are_covered():
    assert {p.name for p in services_that_back_up()} == {
        "sdanalytics-backup.service",
        "sdanalytics-update.service",
    }


@pytest.mark.parametrize("unit", services_that_back_up(), ids=lambda p: p.name)
def test_unit_can_find_oci(unit):
    paths = re.findall(r"^Environment=PATH=(\S+)", unit.read_text(), re.MULTILINE)
    assert paths, f"{unit.name} sets no PATH, so oci (in ~/.local/bin) can't be found"
    assert "/home/ubuntu/.local/bin" in paths[0].split(":")
