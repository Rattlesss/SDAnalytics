"""What gets posted in the report channel for each report.

Deliberately contains NO reporter identity (no mention, name or user ID): Discord
messages aren't covered by the database purge, so PID must never end up in them.
"""

from __future__ import annotations

import discord

from .literal import literal_clip
from .repository import NewReport, ReferenceData

BUG_COLOR = discord.Color.red()
SUGGESTION_COLOR = discord.Color.gold()
EMBED_LIMIT = 6000  # Discord's cap on title + description + all field names and values together
DESCRIPTION_LIMIT = 4000
MIN_DESCRIPTION = 200  # never leave the description empty, whatever the other parts add up to


def _clip(text: str | None, limit: int) -> str | None:
    """Player text shown literally (see literal.py), cut to Discord's limit."""
    return literal_clip(text, limit) if text else None


def report_label(kind: str) -> str:
    return "Suggestion" if kind == "suggestion" else "Bug"


def report_embed(
    report_id: int, report: NewReport, ref: ReferenceData, image_filename: str | None = None
) -> discord.Embed:
    def name(kind: str, option_id: int | None) -> str:
        opt = ref.get(kind, option_id) if option_id is not None else None
        return opt.name if opt else "—"

    is_bug = report.kind != "suggestion"
    prefix = f"{report_label(report.kind)} #{report_id}: "
    embed = discord.Embed(
        title=f"{prefix}{_clip(report.title, 256 - len(prefix))}",
        color=BUG_COLOR if is_bug else SUGGESTION_COLOR,
    )
    if is_bug:
        embed.add_field(name="Type", value=name("bug_types", report.bug_type_id))
    embed.add_field(name="System", value=name("systems", report.system_id))
    embed.add_field(name="Location", value=name("locations", report.location_id))
    if is_bug:
        embed.add_field(name="Platform", value=name("platforms", report.platform_id))
        embed.add_field(name="Version", value=name("versions", report.version_id))
    for label, text in (
        ("Steps to reproduce", report.steps_to_reproduce),
        ("Expected", report.expected_behavior),
        ("Actual", report.actual_behavior),
    ):
        if text:
            embed.add_field(name=label, value=_clip(text, 1024), inline=False)
    # The fields are small and fixed, so the description is what shrinks when a report is at its maximum.
    # The full text is still stored; only this card is shortened.
    room = max(MIN_DESCRIPTION, min(DESCRIPTION_LIMIT, EMBED_LIMIT - len(embed)))
    embed.description = _clip(report.description, room)
    if image_filename:
        embed.set_image(url=f"attachment://{image_filename}")
    return embed
