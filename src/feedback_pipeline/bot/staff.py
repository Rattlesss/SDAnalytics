"""What gets posted in the report channel for each report.

Deliberately contains NO reporter identity (no mention, name or user ID): Discord
messages aren't covered by the database purge, so PID must never end up in them.

A card is a short report: a title block, then one section per part, each set apart by a line.
Parts the player left empty show a dash, so staff can see they were offered and skipped. The dash is
only drawn here; nothing is ever stored in its place.
"""

from __future__ import annotations

from datetime import datetime

import discord

from .labels import display_label
from .literal import literal_clip
from .repository import NewReport, ReferenceData

BUG_COLOR = discord.Color.red()
SUGGESTION_COLOR = discord.Color.gold()
NONE = "—"

# Discord allows 4,000 characters of text in one message built from components, spread over all of it.
TEXT_LIMIT = 4000
# These caps apply after escaping (see literal.py), which can double a text, so they sit just above what
# the forms allow. Normal text is never cut; the description takes whatever room is left.
TITLE_CLIP = 150
STEPS_CLIP, EXPECTED_CLIP, ACTUAL_CLIP = 700, 400, 400
MIN_DESCRIPTION = 200  # never leave the description empty, whatever the other parts add up to


def _clip(text: str | None, limit: int) -> str:
    """Player text shown literally (see literal.py), cut to a limit; a dash when there is none."""
    return literal_clip(text, limit) if text else NONE


def report_label(kind: str) -> str:
    return "Suggestion" if kind == "suggestion" else "Bug"


def _icon(kind: str) -> str:
    return "💡" if kind == "suggestion" else "🐞"


def _details(report: NewReport, ref: ReferenceData) -> str:
    def name(kind: str, option_id: int | None) -> str:
        if option_id is None:
            return NONE
        option = ref.get(kind, option_id)
        return display_label(option.name) if option else NONE

    facts = [("System", name("systems", report.system_id))]
    if report.kind != "suggestion":
        facts = [
            ("Type", name("bug_types", report.bug_type_id)),
            *facts,
            ("Platform", name("platforms", report.platform_id)),
            ("Version", name("versions", report.version_id)),
        ]
    facts.append(("Location", name("locations", report.location_id)))
    return "### Details\n" + "\n".join(f"**{label}** · {value}" for label, value in facts)


def _written_parts(report: NewReport) -> list[str]:
    if report.kind == "suggestion":
        return []
    return [
        f"### Steps to reproduce\n{_clip(report.steps_to_reproduce, STEPS_CLIP)}",
        f"### Expected\n{_clip(report.expected_behavior, EXPECTED_CLIP)}",
        f"### Actual\n{_clip(report.actual_behavior, ACTUAL_CLIP)}",
    ]


def _late_note(reported_at: datetime | None, screenshot_link: str | None) -> str:
    """Only for a card posted afterwards by /backfill: when it was reported, and where its picture is."""
    lines = []
    if reported_at:
        lines.append(f"-# Reported <t:{int(reported_at.timestamp())}:f>")
    if screenshot_link:
        lines.append(f"[Screenshot in the original post]({screenshot_link})")
    return "\n".join(lines)


def report_card(
    report_id: int,
    report: NewReport,
    ref: ReferenceData,
    image_filename: str | None = None,
    *,
    reported_at: datetime | None = None,
    screenshot_link: str | None = None,
) -> discord.ui.LayoutView:
    is_bug = report.kind != "suggestion"
    kicker = f"-# {_icon(report.kind)} {report_label(report.kind)} #{report_id}"
    title = f"{kicker}\n## {_clip(report.title, TITLE_CLIP)}"
    others = [_details(report, ref), *_written_parts(report)]
    if image_filename:
        others.append("### Screenshot")
    late = _late_note(reported_at, screenshot_link)

    # The description is the one part with room to spare, so it shrinks if the rest is long.
    heading = "### Description\n" if is_bug else "### Idea\n"
    used = len(title) + len(heading) + sum(len(part) for part in others) + len(late)
    room = max(MIN_DESCRIPTION, TEXT_LIMIT - used)
    description = heading + _clip(report.description, room)

    # Title block, details, description, the written parts, the picture, the late note: one block each.
    blocks: list[list[discord.ui.Item]] = [
        [discord.ui.TextDisplay(title)],
        [discord.ui.TextDisplay(others[0])],
    ]
    blocks.append([discord.ui.TextDisplay(description)])
    for part in others[1:]:
        block: list[discord.ui.Item] = [discord.ui.TextDisplay(part)]
        if part == "### Screenshot":
            block.append(discord.ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{image_filename}")))
        blocks.append(block)
    if late:
        blocks.append([discord.ui.TextDisplay(late)])

    container: discord.ui.Container = discord.ui.Container(
        accent_color=BUG_COLOR if is_bug else SUGGESTION_COLOR
    )
    for position, block in enumerate(blocks):
        if position:
            container.add_item(discord.ui.Separator())
        for item in block:
            container.add_item(item)
    view = discord.ui.LayoutView(timeout=None)
    view.add_item(container)
    return view
