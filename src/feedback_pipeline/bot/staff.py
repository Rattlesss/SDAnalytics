"""What gets posted in the report channel for each report.

Deliberately contains NO reporter identity (no mention, name or user ID): Discord
messages aren't covered by the database purge, so PID must never end up in them.

A card has two views. The short one (what staff see first) is a title, the main facts and a short
preview of the description. The full one is a report: a title block, then one section per part, each
set apart by a line. Parts the player left empty show a dash, so staff can see they were offered and
skipped. The dash is only drawn here; nothing is ever stored in its place.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

import discord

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
FACT_CLIP = 24  # the longest real choice ("Doesn't work as intended") fits whole; this only guards odd values
FACT_GAP = "\u2003·\u2003"  # em spaces round the dot spread the facts out
PREVIEW_CLIP = 200  # the short view shows this much of the description, on one line


def _clip(text: str | None, limit: int) -> str:
    """Player text shown literally (see literal.py), cut to a limit; a dash when there is none."""
    return literal_clip(text, limit) if text else NONE


def report_label(kind: str) -> str:
    return "Suggestion" if kind == "suggestion" else "Bug"


def _icon(kind: str) -> str:
    return "💡" if kind == "suggestion" else "🐞"


def _name(ref: ReferenceData, kind: str, option_id: int | None) -> str:
    if option_id is None:
        return NONE
    option = ref.get(kind, option_id)
    return option.name if option else NONE


def _cut(value: str) -> str:
    return value if len(value) <= FACT_CLIP else value[: FACT_CLIP - 1].rstrip() + "…"


def _title_block(report_id: int, report: NewReport) -> str:
    kicker = f"-# {_icon(report.kind)} {report_label(report.kind)} #{report_id}"
    return f"{kicker}\n## {_clip(report.title, TITLE_CLIP)}"


def _facts(report: NewReport, ref: ReferenceData) -> list[tuple[str, str]]:
    """The four main facts of a bug (just the system for a suggestion), in reading order."""
    if report.kind == "suggestion":
        return [("System", _name(ref, "systems", report.system_id))]
    return [
        ("Type", _name(ref, "bug_types", report.bug_type_id)),
        ("System", _name(ref, "systems", report.system_id)),
        ("Platform", _name(ref, "platforms", report.platform_id)),
        ("Version", _name(ref, "versions", report.version_id)),
    ]


def _details(report: NewReport, ref: ReferenceData) -> str:
    facts = [*_facts(report, ref), ("Location", _name(ref, "locations", report.location_id))]
    if report.kind == "bug":
        facts.append(("Mods", NONE if report.used_mods is None else "Yes" if report.used_mods else "No"))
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


def _full_blocks(
    report_id: int, report: NewReport, ref: ReferenceData, image_filename: str | None, late: str
) -> list[list[discord.ui.Item]]:
    """Title block, details, description, the written parts, the picture, the late note: one block each."""
    is_bug = report.kind != "suggestion"
    title = _title_block(report_id, report)
    others = [_details(report, ref), *_written_parts(report)]
    if image_filename:
        others.append("### Screenshot")

    # The description is the one part with room to spare, so it shrinks if the rest is long.
    heading = "### Description\n" if is_bug else "### Idea\n"
    used = len(title) + len(heading) + sum(len(part) for part in others) + len(late)
    room = max(MIN_DESCRIPTION, TEXT_LIMIT - used)
    description = heading + _clip(report.description, room)

    blocks: list[list[discord.ui.Item]] = [
        [discord.ui.TextDisplay(title)],
        [discord.ui.TextDisplay(others[0])],
        [discord.ui.TextDisplay(description)],
    ]
    for part in others[1:]:
        block: list[discord.ui.Item] = [discord.ui.TextDisplay(part)]
        if part == "### Screenshot":
            block.append(discord.ui.MediaGallery(discord.MediaGalleryItem(f"attachment://{image_filename}")))
        blocks.append(block)
    if late:
        blocks.append([discord.ui.TextDisplay(late)])
    return blocks


def _short_blocks(
    report_id: int, report: NewReport, ref: ReferenceData, image_filename: str | None, late: str
) -> list[list[discord.ui.Item]]:
    """The title, the main facts, and a one-line preview, however the description is written."""
    title: discord.ui.Item = discord.ui.TextDisplay(_title_block(report_id, report))
    facts = FACT_GAP.join(f"**{label}** {_cut(value)}" for label, value in _facts(report, ref))
    # Whitespace is squeezed so a report full of line breaks can't take up the screen.
    preview = literal_clip(" ".join(report.description.split()), PREVIEW_CLIP)
    texts: list[discord.ui.Item] = [discord.ui.TextDisplay(facts), discord.ui.TextDisplay(preview)]
    body = texts
    if image_filename:
        thumb: discord.ui.Thumbnail = discord.ui.Thumbnail(f"attachment://{image_filename}")
        body = [discord.ui.Section(*texts, accessory=thumb)]
    blocks: list[list[discord.ui.Item]] = [[title], body]
    if late:
        blocks.append([discord.ui.TextDisplay(late)])
    return blocks


def report_card(
    report_id: int,
    report: NewReport,
    ref: ReferenceData,
    image_filename: str | None = None,
    *,
    reported_at: datetime | None = None,
    screenshot_link: str | None = None,
    expanded: bool = True,
    buttons: Sequence[discord.ui.Item] = (),
    status_note: str | None = None,
) -> discord.ui.LayoutView:
    is_bug = report.kind != "suggestion"
    late = _late_note(reported_at, screenshot_link)
    build = _full_blocks if expanded else _short_blocks
    blocks = build(report_id, report, ref, image_filename, late)

    container: discord.ui.Container = discord.ui.Container(
        accent_color=BUG_COLOR if is_bug else SUGGESTION_COLOR
    )
    for position, block in enumerate(blocks):
        if position:
            container.add_item(discord.ui.Separator())
        for item in block:
            container.add_item(item)
    if status_note or buttons:
        container.add_item(discord.ui.Separator())
    if status_note:
        container.add_item(discord.ui.TextDisplay(status_note))
    if buttons:
        container.add_item(discord.ui.ActionRow(*buttons))
    view = discord.ui.LayoutView(timeout=None)
    view.add_item(container)
    return view
