"""What gets posted in the private staff channel for each new report.

Deliberately contains NO reporter identity (no mention, name or user ID): Discord
messages aren't covered by the database purge, so PID must never end up in them.
"""

from __future__ import annotations

import discord

from .repository import NewBug, ReferenceData

BUG_COLOUR = discord.Colour.red()


def _clip(text: str | None, limit: int) -> str | None:
    if not text:
        return None
    return text if len(text) <= limit else text[: limit - 1] + "…"


def bug_embed(report_id: int, bug: NewBug, ref: ReferenceData, image_filename: str | None = None) -> discord.Embed:
    def name(kind: str, option_id: int | None) -> str:
        opt = ref.get(kind, option_id) if option_id is not None else None
        return opt.name if opt else "—"

    embed = discord.Embed(
        title=_clip(f"Bug #{report_id}: {bug.title}", 256),
        description=_clip(bug.description, 4000),
        colour=BUG_COLOUR,
    )
    embed.add_field(name="Type", value=name("bug_types", bug.bug_type_id))
    embed.add_field(name="System", value=name("systems", bug.system_id))
    embed.add_field(name="Location", value=name("locations", bug.location_id))
    embed.add_field(name="Platform", value=name("platforms", bug.platform_id))
    embed.add_field(name="Version", value=name("versions", bug.version_id))
    for label, text in (
        ("Steps to reproduce", bug.steps_to_reproduce),
        ("Expected", bug.expected_behaviour),
        ("Actual", bug.actual_behaviour),
    ):
        if text:
            embed.add_field(name=label, value=_clip(text, 1024), inline=False)
    if image_filename:
        embed.set_image(url=f"attachment://{image_filename}")
    return embed
