"""The hand-off between the running bot and the updater (deploy/update.sh).

Two tiny files in /run/sdbot (a private, in-memory folder only the bot's user can use, see
docker-compose.prod.yml) let the updater swap the bot for a new version without cutting anyone off
in the middle of a report:

  - OPEN_DRAFTS holds how many /report drafts are open right now. Just a number.
    The updater waits for it to reach zero.
  - DRAINING is created by the updater right before the swap. While it exists, people who start
    /report get a polite "try again shortly", because a draft started now would be lost.

Drafts live only in memory, by design (nothing is saved before Submit), so this is how an update
avoids throwing them away.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator, MutableMapping
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .report_panel import ReportPanel

log = logging.getLogger("feedback_bot")

DEFAULT_STATE_DIR = Path("/run/sdbot")
STATE_DIR = Path(os.environ.get("BOT_STATE_DIR", DEFAULT_STATE_DIR))
OPEN_DRAFTS = "sdbot-open-drafts"
DRAINING = "sdbot-draining"

_warned = False  # say a broken folder once, not on every draft

# Each open panel can hold a cleaned screenshot of up to 8 MB (MAX_IMAGE_BYTES), so 10 panels is at most
# about 80 MB of the container's 256 MB.
MAX_OPEN_DRAFTS = 10
BUSY = "The bot is busy right now. Please try again in a few minutes."
UPDATING = "The bot is installing an update. Please press the button again in a minute or two."


def is_draining() -> bool:
    return (STATE_DIR / DRAINING).exists()


def write_open_drafts(count: int) -> None:
    """Record the number of open drafts. Never raises: a full disk must not break /report."""
    path = STATE_DIR / OPEN_DRAFTS
    scratch = path.with_name(path.name + ".tmp")
    try:
        scratch.write_text(f"{count}\n")
        os.replace(scratch, path)  # the updater never sees a half-written number
    except OSError:
        global _warned
        if not _warned:
            _warned = True
            log.warning("couldn't record the open draft count; an update can't wait for open drafts")


class PanelRegistry(MutableMapping[int, "ReportPanel"]):
    """Open /report panels by Discord user ID, in memory only.

    Keeps the draft count file in step with every change, so no code path can forget to.
    """

    def __init__(self) -> None:
        self._panels: dict[int, ReportPanel] = {}
        write_open_drafts(0)

    def __getitem__(self, user_id: int) -> ReportPanel:
        return self._panels[user_id]

    def __setitem__(self, user_id: int, panel: ReportPanel) -> None:
        self._panels[user_id] = panel
        write_open_drafts(len(self._panels))

    def __delitem__(self, user_id: int) -> None:
        del self._panels[user_id]
        write_open_drafts(len(self._panels))

    def __iter__(self) -> Iterator[int]:
        return iter(self._panels)

    def has_room_for(self, user_id: int) -> bool:
        """Someone who already has a panel replaces it, so they never need a second slot."""
        return user_id in self._panels or len(self._panels) < MAX_OPEN_DRAFTS

    def __len__(self) -> int:
        return len(self._panels)
