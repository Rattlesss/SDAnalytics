"""Discord bot entry point.

Run (from the repo root, venv active, .env filled in):
    PYTHONPATH=src python -m feedback_pipeline.bot

Commands:
    /set-report-channel  -> (Manage Server) choose where report cards are posted.
    /backfill            -> (Manage Server) post any reports missing from that channel.
    /set-changelog-channel, /backfill-changelog
                         -> (Manage Server) where release notes are posted, and filling it in.
    /report              -> a private panel for reporting a bug or making a suggestion.
                            Saved to Postgres and posted to the report channel.
    /my-data, /forget-me -> see, or delete, the Discord user ID the bot holds about you.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from typing import cast

import discord
from discord import app_commands
from discord.ext import tasks
from dotenv import load_dotenv
from psycopg_pool import AsyncConnectionPool

from ..migrate import REPO_ROOT
from . import announce
from . import repository as repo
from .card_toggle import CardToggle, card_view
from .changelog_commands import register_changelog_commands
from .maintenance import BUSY, UPDATING, PanelRegistry, is_draining
from .privacy_commands import register_privacy_commands
from .report_panel import ReportPanel

# Never log Discord user IDs or names: logs aren't covered by the PID purge.
log = logging.getLogger("feedback_bot")

BACKFILL_BATCH = 50  # cards per /backfill, well inside Discord's time limit for a reply


def require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"error: {name} is not set (see .env.example)")
    return value


class FeedbackBot(discord.Client):
    def __init__(self, *, database_url: str, guild_id: int):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)
        self.guild = discord.Object(id=guild_id)
        self.posting = asyncio.Lock()  # so /backfill and /report never post one card twice
        self.changelog_lock = asyncio.Lock()  # likewise for release notes
        # Small pool: free-tier databases allow few connections.
        self.pool = AsyncConnectionPool(database_url, min_size=1, max_size=3, open=False)
        self.ref = repo.ReferenceData()
        # Open /report panels and last submit times, by Discord user ID. Memory only,
        # never logged or stored: a draft is gone after 15 idle minutes or a restart.
        # (The registry also tells the updater how many drafts are open, so it can wait.)
        self.report_panels = PanelRegistry()
        self.last_submit: dict[int, float] = {}

    async def setup_hook(self) -> None:
        await self.pool.open()
        await self.reload_reference_data()
        self.refresh_reference_data.start()
        self.announce_changelog.start()
        self.add_dynamic_items(CardToggle)  # the Full report / Collapse buttons on cards already posted
        register_commands(self)
        # Guild-only sync: commands show up immediately in that one server.
        self.tree.copy_global_to(guild=self.guild)
        await self.tree.sync(guild=self.guild)
        log.info("commands synced")

    async def close(self) -> None:
        await self.pool.close()
        await super().close()

    async def reload_reference_data(self) -> None:
        async with self.pool.connection() as conn:
            self.ref = await repo.load_reference_data(conn)

    @tasks.loop(minutes=10)
    async def refresh_reference_data(self) -> None:
        try:
            await self.reload_reference_data()
        except Exception:
            log.exception("reference data refresh failed; keeping previous copy")

    @tasks.loop(minutes=10)
    async def announce_changelog(self) -> None:
        """At startup, then every 10 minutes: post the release notes of a version that just started."""
        try:
            await announce.announce_new(self)
        except Exception:
            log.exception("changelog announcement failed; will try again")

    @announce_changelog.before_loop
    async def _before_announce_changelog(self) -> None:
        await self.wait_until_ready()

    async def report_channel(self) -> discord.TextChannel | None:
        """The channel chosen with /set-report-channel, or None if there isn't one yet."""
        async with self.pool.connection() as conn:
            channel_id = await repo.get_report_channel(conn)
        if channel_id is None:
            return None
        # /set-report-channel only accepts text channels, so that is what was stored.
        channel = self.get_channel(channel_id) or await self.fetch_channel(channel_id)
        return cast(discord.TextChannel, channel)

    async def backfill(self, channel, limit: int = BACKFILL_BATCH) -> tuple[int, int]:
        """Post cards the channel is missing. Returns (posted, still missing)."""
        async with self.pool.connection() as conn:
            missing = await repo.reports_missing_card(conn, channel.id)
            names = await repo.load_all_names(conn)
        posted = 0
        for card in missing[:limit]:
            link = None
            if card.screenshot_at:
                where = "/".join(str(part) for part in (self.guild.id, *card.screenshot_at))
                link = f"https://discord.com/channels/{where}"
            view = card_view(
                card.report_id, card.report, names, reported_at=card.created_at, screenshot_link=link
            )
            async with self.posting:
                async with self.pool.connection() as conn:
                    if await repo.has_report_card(conn, card.report_id, channel.id):
                        continue
                message = await channel.send(view=view, allowed_mentions=discord.AllowedMentions.none())
                async with self.pool.connection() as conn:
                    await repo.add_report_card(conn, card.report_id, channel.id, message.id)
            posted += 1
        return posted, max(len(missing) - limit, 0)


# ---------------------------------------------------------------------------
# Slash commands
# ---------------------------------------------------------------------------
def register_commands(bot: FeedbackBot) -> None:
    @bot.tree.command(name="report", description="Report a bug or suggest an improvement")
    @app_commands.guild_only()
    async def report(interaction: discord.Interaction) -> None:
        # The updater is about to swap the bot: a new draft would be lost, so ask them to retry.
        # Someone already writing a report carries on (the updater waits for those).
        if is_draining() and interaction.user.id not in bot.report_panels:
            await interaction.response.send_message(UPDATING, ephemeral=True)
            return
        # Every panel holds a screenshot in memory, so only a few people can write at once.
        if not bot.report_panels.has_room_for(interaction.user.id):
            await interaction.response.send_message(BUSY, ephemeral=True)
            return
        # One draft per person: running /report again picks up where they left off.
        previous = bot.report_panels.get(interaction.user.id)
        draft = previous.replace() if previous else None
        panel = ReportPanel(bot, interaction.user.id, draft)
        bot.report_panels[interaction.user.id] = panel
        panel.start(interaction)  # the idle clock; an unsent panel simply expires
        file = panel.screenshot_file()
        await interaction.response.send_message(
            view=panel, ephemeral=True, files=[file] if file else discord.utils.MISSING
        )

    @bot.tree.command(name="set-report-channel", description="Choose where new report cards are posted")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(channel="A private staff channel")
    async def set_report_channel(interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        allowed = channel.permissions_for(channel.guild.me)
        missing = [
            label
            for label, ok in (
                ("View Channel", allowed.view_channel),
                ("Send Messages", allowed.send_messages),
                ("Embed Links", allowed.embed_links),
                ("Attach Files", allowed.attach_files),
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
        async with bot.pool.connection() as conn:
            await repo.set_report_channel(conn, channel.id)
        warning = ""
        if channel.permissions_for(channel.guild.default_role).view_channel:
            warning = "\n**Warning:** everyone in the server can see that channel."
        await interaction.response.send_message(
            f"Report cards will be posted in {channel.mention}. "
            f"Use /backfill to add earlier reports.{warning}",
            ephemeral=True,
        )

    @bot.tree.command(name="backfill", description="Post earlier reports missing from the report channel")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def backfill(interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        channel = await bot.report_channel()
        if channel is None:
            await interaction.followup.send("Run /set-report-channel first.", ephemeral=True)
            return
        posted, remaining = await bot.backfill(channel)
        message = f"Posted {posted} missing report card(s) in {channel.mention}."
        if remaining:
            message += f" {remaining} still to go: run /backfill again."
        await interaction.followup.send(message, ephemeral=True)

    register_changelog_commands(bot)
    register_privacy_commands(bot)

    @bot.tree.error
    async def on_app_command_error(
        interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        log.exception("command error", exc_info=error)
        send = (
            interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
        )
        await send("Sorry, something went wrong. Please try again later.", ephemeral=True)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    load_dotenv(REPO_ROOT / ".env")
    bot = FeedbackBot(
        database_url=require_env("DATABASE_URL"),
        guild_id=int(require_env("DISCORD_GUILD_ID")),
    )
    bot.run(require_env("DISCORD_BOT_TOKEN"), log_handler=None)


if __name__ == "__main__":
    main()
