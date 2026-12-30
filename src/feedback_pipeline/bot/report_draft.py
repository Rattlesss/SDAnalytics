"""The rules behind the /report panel, with no Discord UI so they can be tested on their own.

Holds what the reporter has filled in so far (ReportDraft), which dropdowns to show,
how long a draft may sit idle, and the fixed texts. Nothing here touches the database.
Drafts live only in memory and are dropped after IDLE_TIMEOUT without any clicks.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from . import repository as repo

IDLE_TIMEOUT = 15 * 60  # a draft with no clicks for this long is dropped
FORM_TIMEOUT = 60 * 60  # how long someone may spend typing in one form

# How much a player can type. Short on purpose: a staff card holds 4,000 characters of text in all, and
# these always fit with room to spare. The database accepts more (title 200, description 4,000, steps 2,000,
# expected and actual 1,000), so saved reports are unaffected.
TITLE_MAX = 100
DESCRIPTION_MAX = 1500
STEPS_MAX = 700
EXPECTED_MAX = 400
ACTUAL_MAX = 400
STALE_GRACE = 60 * 60  # old panels keep answering ("expired") for this long
SUBMIT_COOLDOWN = 60  # seconds between submitted reports, per person
DAILY_LIMIT = 5  # reports a person may send in any DAILY_WINDOW_HOURS (staff are exempt)
DAILY_WINDOW_HOURS = 24

UNLISTED = "unlisted"  # select value for "Other / not listed"
UNLISTED_LABEL = "Other / not listed"
SCREENSHOT_NAME = "screenshot"

BUG, SUGGESTION = "bug", "suggestion"

EXPIRED = (
    f"This draft expired after {IDLE_TIMEOUT // 60} minutes without activity, so it was deleted. "
    "Press a report button to start again."
)
REPLACED = "This panel was replaced by a newer one. Use the latest panel."
CANCELLED = "Report cancelled. Nothing was saved."


REPO_URL = "https://github.com/Rattlesss/SDAnalytics/blob/main"
PRIVACY_URL = f"{REPO_URL}/PRIVACY.md"  # shown as a masked link so the long URL stays hidden
LICENSE_URL = f"{REPO_URL}/LICENSE-ADDENDUM.md"


def start_subtext() -> str:
    """Small print on the first screen; the full privacy details live in PRIVACY.md."""
    return (
        f"-# Refer to our [privacy policy](<{PRIVACY_URL}>) for how your data is handled.\n\n"
        "-# Use of the bot means you agree to the terms of the privacy policy and "
        f"[licensing rules](<{LICENSE_URL}>)."
    )


def draft_note() -> str:
    """Three small lines on the form: the consent line, the draft timeout (from IDLE_TIMEOUT, to match
    the timer) and the promise that nothing is kept before Submit."""
    minutes = IDLE_TIMEOUT // 60
    return (
        "-# Submitting stores your Discord user ID with the report; "
        f"see the [privacy policy](<{PRIVACY_URL}>).\n"
        f"-# Your draft is deleted after {minutes} minutes of inactivity.\n"
        "-# No data is permanently saved until you submit the form."
    )


def clip(text: str, limit: int) -> str:
    """One line of at most `limit` characters, for previews on the panel."""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


# ---------------------------------------------------------------------------
# The draft
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DetailField:
    ref_kind: str  # attribute of ReferenceData holding the options
    column: str  # NewReport field
    label: str  # shown as the dropdown's placeholder
    short: str  # used in "Still needed: ..."
    shown_for: frozenset[str]
    required_for: frozenset[str] = frozenset()
    prefix: str = ""  # put before the answer in the one-line summary ("Mods: No")
    unlisted: bool = True  # offer "Other / not listed"; a yes/no question has no such answer


# The dropdowns on the Details page, in the order they are asked.
DETAILS: tuple[DetailField, ...] = (
    DetailField(
        "bug_types", "bug_type_id", "What went wrong?", "what went wrong", frozenset({BUG}), frozenset({BUG})
    ),
    DetailField(
        "systems",
        "system_id",
        "Where in the game?",
        "where in the game",
        frozenset({BUG, SUGGESTION}),
        frozenset({BUG}),
    ),
    DetailField(
        "platforms", "platform_id", "What are you playing on?", "platform", frozenset({BUG}), frozenset({BUG})
    ),
    DetailField(
        "versions", "version_id", "Which game version?", "game version", frozenset({BUG}), frozenset({BUG})
    ),
    DetailField(
        "used_mods",
        "used_mods",
        "Have you ever used mods?",
        "mods",
        frozenset({BUG}),
        frozenset({BUG}),
        prefix="Mods: ",
        unlisted=False,
    ),
)

# The place has its own page: three lists, one answer. It is never required.
LOCATION = DetailField(
    "locations", "location_id", "Where did it happen?", "place", frozenset({BUG, SUGGESTION})
)
LOCATION_GROUPS = (
    ("civilian", "Cities & Civilian Locations"),
    ("military", "Military & Government"),
    ("survivor", "Survivor Areas & Safe Zones"),
)


@dataclass
class ReportDraft:
    kind: str | None = None
    title: str | None = None
    description: str | None = None
    steps: str | None = None
    expected: str | None = None
    actual: str | None = None
    # column -> option id, or None for "Other / not listed". Absent = not answered yet.
    answers: dict[str, int | None] = field(default_factory=dict)
    screenshot: tuple[bytes, str] | None = None  # cleaned image and its content type

    def details(self) -> list[DetailField]:
        return [f for f in DETAILS if self.kind in f.shown_for]

    @property
    def described(self) -> bool:
        return bool(self.title and self.description)

    def details_done(self) -> bool:
        return all(f.column in self.answers for f in self.details() if self.kind in f.required_for)

    def missing_details(self) -> list[str]:
        return [
            f.short for f in self.details() if self.kind in f.required_for and f.column not in self.answers
        ]

    def missing(self) -> list[str]:
        return ([] if self.described else ["a description"]) + self.missing_details()

    @property
    def ready(self) -> bool:
        return self.kind is not None and not self.missing()

    def to_report(self) -> repo.NewReport:
        # Only the fields shown for this kind are kept, so switching Bug -> Suggestion
        # can't smuggle bug-only answers into a suggestion.
        shown = {f.column for f in self.details()} | {LOCATION.column}
        ids: dict[str, Any] = {c: v for c, v in self.answers.items() if c in shown}
        if ids.get("used_mods") is not None:
            ids["used_mods"] = bool(ids["used_mods"])  # stored as 1 or 0 in the draft, like the other answers
        if self.kind == SUGGESTION:
            return repo.NewReport(
                title=self.title or "", description=self.description or "", kind=SUGGESTION, **ids
            )
        return repo.NewReport(
            title=self.title or "",
            description=self.description or "",
            kind=BUG,
            steps_to_reproduce=self.steps,
            expected_behavior=self.expected,
            actual_behavior=self.actual,
            **ids,
        )

    def forget(self) -> None:
        """Drop everything the reporter typed or uploaded."""
        self.__dict__.update(ReportDraft().__dict__)


def dropdown_choices(options: list[repo.Option], unlisted: bool = True) -> list[tuple[str, str]]:
    """[(label, value)] for one dropdown: the names as stored, the ids as values, plus
    "Other / not listed" unless the list already has its own "Other". The database tests
    keep every list under Discord's 25-choice limit."""
    choices = [(o.name + ("" if o.supported else " [Unsupported]"), str(o.id)) for o in options]
    if unlisted and not any(o.name.strip().lower() == "other" for o in options):
        choices.append((UNLISTED_LABEL, UNLISTED))
    return choices


# ---------------------------------------------------------------------------
# Idle timer: fires once after a period with no activity. Each reset restarts it.
# ---------------------------------------------------------------------------
class IdleTimer:
    def __init__(self, on_expire: Callable[[], Awaitable[None]]):
        self._on_expire = on_expire
        self._task: asyncio.Task[None] | None = None

    def reset(self, seconds: float) -> None:
        self.cancel()
        self._task = asyncio.get_running_loop().create_task(self._fire(seconds))

    def cancel(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None

    async def _fire(self, seconds: float) -> None:
        await asyncio.sleep(seconds)
        self._task = None  # so on_expire may cancel() or reset() without cancelling itself
        await self._on_expire()
