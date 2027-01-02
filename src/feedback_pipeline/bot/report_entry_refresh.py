"""/refresh-report-panel: edit the public buttons message in place, so a wording or button change never means
deleting and reposting it (the channel holds other staff messages too).

Only the bot's own message that carries the report buttons can be edited, so the command can't be pointed at a
report card, the changelog or anyone's message. Nothing is stored and nothing is logged.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

import discord
from discord import app_commands

from . import repository as repo
from .report_entry import NO_PINGS, entry_view

if TYPE_CHECKING:
    from .__main__ import FeedbackBot

# "Copy Message Link" gives exactly this shape; the older domains and the preview apps are accepted too.
LINK = re.compile(
    r"https://(?:ptb\.|canary\.)?discord(?:app)?\.com/channels/(?P<guild>\d+)/(?P<channel>\d+)/(?P<message>\d+)"
)
BUTTON_PREFIX = "report:start:"


def panel_address(text: str, guild_id: int) -> tuple[int, int] | None:
    """(channel id, message id) from a link into this server, or None."""
    found = LINK.fullmatch(text.strip())
    if found is None or int(found["guild"]) != guild_id:
        return None
    return int(found["channel"]), int(found["message"])


def _walk(components: Any) -> Iterator[Any]:
    for component in components:
        yield component
        yield from _walk(getattr(component, "children", ()))
        accessory = getattr(component, "accessory", None)
        if accessory is not None:
            yield accessory


def is_panel(message: Any, bot_id: int) -> bool:
    """True only for the bot's own message that has the Report a bug / Suggest something buttons."""
    if message.author.id != bot_id:
        return False
    buttons = (c for c in _walk(message.components) if isinstance(c, discord.components.Button))
    return any(b.custom_id is not None and b.custom_id.startswith(BUTTON_PREFIX) for b in buttons)


def register_refresh_command(bot: FeedbackBot) -> None:
    @bot.tree.command(
        name="refresh-report-panel", description="Update the report buttons message to the latest text"
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @app_commands.describe(
        message="Right-click the old report buttons message, Copy Message Link, and paste it"
    )
    async def refresh_report_panel(interaction: discord.Interaction, message: str) -> None:
        async def say(text: str) -> None:
            await interaction.response.send_message(text, ephemeral=True)

        address = panel_address(message, bot.guild.id)
        if address is None:
            await say("Paste a link to the report buttons message (right-click it, Copy Message Link).")
            return
        channel_id, message_id = address
        async with bot.pool.connection() as conn:
            cards_channel = await repo.get_report_channel(conn)
        if channel_id == cards_channel:
            await say(
                "That's the channel for report cards. The public buttons are never there, so I won't edit it."
            )
            return
        channel = bot.get_channel(channel_id)
        fetch = getattr(channel, "fetch_message", None)  # missing: unknown channel, or a category or forum
        if fetch is None:
            await say("I can't find that channel. Check that I can see it.")
            return
        try:
            old = await fetch(message_id)
        except discord.NotFound, discord.Forbidden:
            await say("I can't find that message. Check the link, and that I can read that channel.")
            return
        if bot.user is None or not is_panel(old, bot.user.id):
            await say("That isn't the report panel (my message with the report buttons).")
            return
        try:
            await old.edit(view=entry_view(), allowed_mentions=NO_PINGS)
        except discord.HTTPException:
            await say("I couldn't edit that message. Check my permissions in that channel and try again.")
            return
        await say(f"Updated the report buttons in {getattr(channel, 'mention', 'that channel')}.")
