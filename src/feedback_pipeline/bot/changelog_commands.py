"""/set-changelog-channel and /backfill-changelog (Manage Server only)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands

from . import announce, changelog
from . import repository as repo

if TYPE_CHECKING:
    from .__main__ import FeedbackBot

UNREADABLE = (
    "I can't read my changelog right now, so I haven't posted or changed anything. Please try again later."
)


def register_changelog_commands(bot: FeedbackBot) -> None:
    @bot.tree.command(name="set-changelog-channel", description="Choose where release notes are posted")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(channel="The channel for release notes")
    async def set_changelog_channel(interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        allowed = channel.permissions_for(channel.guild.me)
        missing = [
            label
            for label, ok in (
                ("View Channel", allowed.view_channel),
                ("Send Messages", allowed.send_messages),
            )
            if not ok
        ]
        if missing:
            await interaction.response.send_message(
                f"I can't post in {channel.mention} yet. Give me these permissions there, "
                f"then run this again: {', '.join(missing)}.",
                ephemeral=True,
            )
            return
        newest = changelog.newest_label(changelog.load_entries())
        if newest is None:
            await interaction.response.send_message(UNREADABLE, ephemeral=True)
            return
        async with bot.pool.connection() as conn:
            await repo.set_changelog_channel(conn, channel.id, newest)
        await interaction.response.send_message(
            f"Release notes will be posted in {channel.mention} each time a new version starts. "
            "Use /backfill-changelog to post the earlier ones.",
            ephemeral=True,
        )

    @bot.tree.command(name="backfill-changelog", description="Post release notes the channel hasn't had yet")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(preview="List what would be posted without posting it")
    async def backfill_changelog(interaction: discord.Interaction, preview: bool = False) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        found = await announce.target(bot)
        if found is None:
            await interaction.followup.send("Run /set-changelog-channel first.", ephemeral=True)
            return
        setting, channel = found
        entries = changelog.load_entries()
        if not entries:
            await interaction.followup.send(UNREADABLE, ephemeral=True)
            return
        async with bot.pool.connection() as conn:
            posted = await repo.posted_versions(conn, setting.channel_id)
        todo = changelog.to_backfill(entries, posted)
        mention = getattr(channel, "mention", "that channel")
        if not todo:
            await interaction.followup.send(
                f"Nothing to post: {mention} already has every release note.", ephemeral=True
            )
            return
        if preview:
            versions = ", ".join(entry.label for entry in todo)
            await interaction.followup.send(
                f"Would post {len(todo)} release note(s) in {mention}, oldest first: {versions}. "
                "Nothing was posted.",
                ephemeral=True,
            )
            return
        batch = todo[: announce.BACKFILL_LIMIT]
        sent = await announce.post_entries(bot, channel, batch)
        if sent < len(batch):
            message = (
                f"Posted {sent} of {len(batch)} in {mention}, then Discord refused a message. Check my "
                "permissions there (View Channel, Send Messages), then run this again."
            )
        else:
            message = f"Posted {sent} release note(s) in {mention}."
            if len(todo) > len(batch):
                message += f" {len(todo) - len(batch)} still to go: run /backfill-changelog again."
        await interaction.followup.send(message, ephemeral=True)
