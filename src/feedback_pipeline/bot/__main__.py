"""Discord bot entry point.

Run (from the repo root, venv active, .env filled in):
    PYTHONPATH=src python -m feedback_pipeline.bot

Commands:
    /bug  -> pick type/system/location/platform/version (+ optional screenshot),
             then a form for the text. Saved to Postgres and posted to the staff channel.
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import sys

import discord
from discord import app_commands
from discord.ext import tasks
from dotenv import load_dotenv
from psycopg_pool import AsyncConnectionPool

from ..migrate import REPO_ROOT
from . import repository as repo
from .images import BadImage, convert_image
from .staff import bug_embed
from .validation import (
    MAX_IMAGE_BYTES,
    blank_to_none,
    check_image,
    parse_option_id,
    safe_image_filename,
)

# Never log Discord user IDs or names: logs aren't covered by the PID purge.
log = logging.getLogger("feedback_bot")

# Decoding pictures takes memory; do one at a time on the small server.
_converting = asyncio.Semaphore(1)

PRIVACY_LINE = (
    "Your Discord user ID is stored with this report so it can be followed up, "
    "and is deleted automatically 7 days after the report is closed "
    "(backup copies within a further 14 days)."
)


def require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"error: {name} is not set (see .env.example)")
    return value


class FeedbackBot(discord.Client):
    def __init__(self, *, database_url: str, guild_id: int, staff_channel_id: int):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)
        self.guild = discord.Object(id=guild_id)
        self.staff_channel_id = staff_channel_id
        # Small pool: free-tier databases allow few connections.
        self.pool = AsyncConnectionPool(database_url, min_size=1, max_size=3, open=False)
        self.ref = repo.ReferenceData()

    async def setup_hook(self) -> None:
        await self.pool.open()
        await self.reload_reference_data()
        self.refresh_reference_data.start()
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

    async def staff_channel(self) -> discord.abc.Messageable:
        channel = self.get_channel(self.staff_channel_id)
        return channel or await self.fetch_channel(self.staff_channel_id)


# ---------------------------------------------------------------------------
# The form (modal) shown after /bug
# ---------------------------------------------------------------------------
class BugModal(discord.ui.Modal, title="Report a bug"):
    bug_title = discord.ui.TextInput(label="Title", max_length=200, placeholder="Short summary")
    description = discord.ui.TextInput(
        label="What happened?", style=discord.TextStyle.paragraph, max_length=4000
    )
    steps = discord.ui.TextInput(
        label="Steps to reproduce", style=discord.TextStyle.paragraph, max_length=2000,
        required=False, placeholder="1. Go to...\n2. Do...\n3. See...",
    )
    expected = discord.ui.TextInput(
        label="What did you expect?", style=discord.TextStyle.paragraph, max_length=1000, required=False
    )
    actual = discord.ui.TextInput(
        label="What actually happened instead?", style=discord.TextStyle.paragraph, max_length=1000,
        required=False,
    )

    def __init__(self, bot: FeedbackBot, choices: dict, screenshot: discord.Attachment | None):
        super().__init__(timeout=15 * 60)
        self.bot = bot
        self.choices = choices
        self.screenshot = screenshot

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)

        bug = repo.NewBug(
            title=self.bug_title.value.strip(),
            description=self.description.value.strip(),
            steps_to_reproduce=blank_to_none(self.steps.value),
            expected_behaviour=blank_to_none(self.expected.value),
            actual_behaviour=blank_to_none(self.actual.value),
            **self.choices,
        )

        try:
            async with self.bot.pool.connection() as conn:
                async with conn.transaction():
                    report_id = await repo.create_bug(conn, interaction.user.id, bug)
        except Exception:
            log.exception("saving bug report failed")
            await interaction.followup.send(
                "Sorry, something went wrong saving your report. Please try again later.", ephemeral=True
            )
            return
        log.info("bug #%s saved", report_id)

        image_note = await self.post_to_staff(report_id, bug)
        await interaction.followup.send(
            f"Thanks! Your report was saved as **Bug #{report_id}**.{image_note}\n-# {PRIVACY_LINE}",
            ephemeral=True,
        )

    async def load_screenshot(self, report_id: int) -> tuple[discord.File | None, str | None, int, str]:
        """Download the screenshot and re-save it as a clean PNG or JPEG.
        Returns (file to post, image type, size in bytes, note for the user)."""
        if not self.screenshot:
            return None, None, 0, ""
        try:
            data = await self.screenshot.read()
            async with _converting:
                # In a thread, so the bot keeps responding while it works.
                data, image_type = await asyncio.to_thread(convert_image, data)
        except BadImage as problem:
            log.info("screenshot for bug #%s rejected: %s", report_id, problem)
            return None, None, 0, f" ({problem} It wasn't kept.)"
        except Exception:
            log.exception("reading screenshot for bug #%s failed", report_id)
            return None, None, 0, " (The screenshot couldn't be saved.)"

        file = discord.File(io.BytesIO(data), filename=safe_image_filename(report_id, image_type))
        return file, image_type, len(data), ""

    async def post_to_staff(self, report_id: int, bug: repo.NewBug) -> str:
        """Post the report (and screenshot) to the staff channel. The report is already
        saved, so failures here are logged and reported, not fatal."""
        file, image_type, size, note = await self.load_screenshot(report_id)
        try:
            channel = await self.bot.staff_channel()
            message = await channel.send(
                embed=bug_embed(report_id, bug, self.bot.ref, file.filename if file else None),
                file=file or discord.utils.MISSING,
            )
        except Exception:
            log.exception("posting bug #%s to staff channel failed", report_id)
            return " (The screenshot couldn't be saved.)" if self.screenshot else ""

        if not file:
            return note
        try:
            async with self.bot.pool.connection() as conn:
                await repo.add_attachment(
                    conn, report_id, message.channel.id, message.id,
                    # Use the name we sent: when an image is shown inside an embed,
                    # Discord doesn't list it in message.attachments.
                    file.filename,
                    image_type,          # type and size of the converted copy
                    size,
                )
        except Exception:
            log.exception("recording screenshot for bug #%s failed", report_id)
            return " (The screenshot couldn't be saved.)"
        return ""

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        log.exception("bug form error", exc_info=error)
        send = interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
        await send("Sorry, something went wrong. Please try again later.", ephemeral=True)


# ---------------------------------------------------------------------------
# Slash commands
# ---------------------------------------------------------------------------
def register_commands(bot: FeedbackBot) -> None:
    def autocomplete_for(kind: str):
        async def _complete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
            needle = current.lower()
            options = [o for o in getattr(bot.ref, kind) if needle in o.name.lower()]
            return [app_commands.Choice(name=o.name, value=str(o.id)) for o in options[:25]]
        return _complete

    @bot.tree.command(name="bug", description="Report a bug in the game")
    @app_commands.guild_only()
    @app_commands.checks.cooldown(1, 60, key=lambda i: i.user.id)  # 1 report per minute per user
    @app_commands.describe(
        bug_type="What kind of bug is it?",
        system="Which part of the game?",
        platform="What are you playing on?",
        version="Which game version?",
        location="Where in the world did it happen? (optional)",
        screenshot="One screenshot, up to 8 MB (optional)",
    )
    @app_commands.autocomplete(
        bug_type=autocomplete_for("bug_types"),
        system=autocomplete_for("systems"),
        platform=autocomplete_for("platforms"),
        version=autocomplete_for("versions"),
        location=autocomplete_for("locations"),
    )
    async def bug(
        interaction: discord.Interaction,
        bug_type: str,
        system: str,
        platform: str,
        version: str,
        location: str | None = None,
        screenshot: discord.Attachment | None = None,
    ) -> None:
        picked = {
            "bug_type_id": ("bug_types", bug_type, "bug type"),
            "system_id": ("systems", system, "system"),
            "platform_id": ("platforms", platform, "platform"),
            "version_id": ("versions", version, "version"),
            "location_id": ("locations", location, "location"),
        }
        choices: dict[str, int | None] = {}
        for key, (kind, raw, label) in picked.items():
            option_id = parse_option_id(raw)
            if raw is not None and (option_id is None or bot.ref.get(kind, option_id) is None):
                await interaction.response.send_message(
                    f"Please pick a {label} from the list.", ephemeral=True
                )
                return
            choices[key] = option_id

        if screenshot is not None:
            problem = check_image(screenshot.content_type, screenshot.size)
            if problem:
                await interaction.response.send_message(problem, ephemeral=True)
                return

        await interaction.response.send_modal(BugModal(bot, choices, screenshot))

    @bot.tree.error
    async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        if isinstance(error, app_commands.CommandOnCooldown):
            message = f"You can send another report in {error.retry_after:.0f} seconds."
        else:
            log.exception("command error", exc_info=error)
            message = "Sorry, something went wrong. Please try again later."
        send = interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
        await send(message, ephemeral=True)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    load_dotenv(REPO_ROOT / ".env")
    bot = FeedbackBot(
        database_url=require_env("DATABASE_URL"),
        guild_id=int(require_env("DISCORD_GUILD_ID")),
        staff_channel_id=int(require_env("DISCORD_STAFF_CHANNEL_ID")),
    )
    bot.run(require_env("DISCORD_BOT_TOKEN"), log_handler=None)


if __name__ == "__main__":
    main()
