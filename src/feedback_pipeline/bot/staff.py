"""What gets posted in the report channel for each report.

Deliberately contains NO reporter identity (no mention, name or user ID): Discord
messages aren't covered by the database purge, so PID must never end up in them.
"""

from __future__ import annotations

import discord

from .repository import NewReport, ReferenceData

BUG_COLOUR = discord.Colour.red()
SUGGESTION_COLOUR = discord.Colour.gold()


def _clip(text: str | None, limit: int) -> str | None:
    if not text:
        return None
    return text if len(text) <= limit else text[: limit - 1] + "…"


def report_label(kind: str) -> str:
    return "Suggestion" if kind == "suggestion" else "Bug"


def report_embed(
    report_id: int, report: NewReport, ref: ReferenceData, image_filename: str | None = None
) -> discord.Embed:
    def name(kind: str, option_id: int | None) -> str:
        opt = ref.get(kind, option_id) if option_id is not None else None
        return opt.name if opt else "—"

    is_bug = report.kind != "suggestion"
    embed = discord.Embed(
        title=_clip(f"{report_label(report.kind)} #{report_id}: {report.title}", 256),
        description=_clip(report.description, 4000),
        colour=BUG_COLOUR if is_bug else SUGGESTION_COLOUR,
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
        ("Expected", report.expected_behaviour),
        ("Actual", report.actual_behaviour),
    ):
        if text:
            embed.add_field(name=label, value=_clip(text, 1024), inline=False)
    if image_filename:
        embed.set_image(url=f"attachment://{image_filename}")
    return embed
