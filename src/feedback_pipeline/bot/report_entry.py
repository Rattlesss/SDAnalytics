"""The message in a locked channel: press a button, get the private report panel.

Nothing about the person is kept here. A button only opens the same panel `/report` opens, and that
panel is visible to the one person who pressed it.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import discord
from discord import app_commands

from . import repository as repo
from .access import is_staff
from .maintenance import BUSY, UPDATING, is_draining
from .report_draft import BUG, IDLE_TIMEOUT, LICENSE_URL, PRIVACY_URL, SUGGESTION
from .report_panel import ReportPanel

if TYPE_CHECKING:
    from .__main__ import FeedbackBot

ENTRY_TEMPLATE = r"report:start:(?P<kind>bug|suggestion)"
NO_PINGS = discord.AllowedMentions.none()

# Retention periods in days are deliberately not written here: they live in the privacy policy only.
# The draft timeout is built from IDLE_TIMEOUT so the card can never disagree with the timer.
ABOUT = (
    "## SDAnalytics\n"
    "SDAnalytics is SurrounDead's bug and suggestion tracker. It replaces the old report threads "
    "with one guided form, so every report arrives complete and in the same format.\n\n"
    "### Why it exists\n"
    "Reports in threads were hard to search, compare, or count. We've spent a lot of time and effort "
    "trying to sort through them, but there's only so much a thread can do. With this new bot, each "
    "report is saved with its type, game system, platform, version, and location, plus optional steps "
    "to reproduce and a screenshot. This standardized information lets the development team sort and "
    "filter reports, spot patterns, and see what the community wants the most. An internal dashboard is "
    "also made using this data, giving staff a quick and easy way to visualize y'all's needs.\n\n"
    "### How it works\n"
    "Answer a few questions, and press **Submit**. Nothing is saved until you submit your form. Your "
    "report goes to a private staff channel, and nobody but moderators and staff can see what you wrote.\n\n"
    "### Your data\n"
    "Your Discord ID is stored only so the report can be followed up on if needed, and it is permanently "
    "removed shortly after the report is closed. Moderators can see who sent a report, privately, to follow "
    "up or deal with misuse. Staff review every report first, and a report they deny is deleted soon after. "
    "The privacy policy linked below includes any information you may need. "
    "This bot aims to comply with GDPR and California privacy law."
)
LINKS = (
    "### Links & Information\n"
    f"- [Privacy](<{PRIVACY_URL}>)\n"
    f"- [Licensing](<{LICENSE_URL}>)\n"
    "- See or delete your Discord ID at any time with `/my-data` and `/forget-me`"
)
MAKE = (
    "### Make a report\n"
    "Press a button below. No data is permanently stored until you hit **Submit**. "
    f"Drafts are deleted after {IDLE_TIMEOUT // 60} minutes of inactivity."
)


async def open_report_panel(bot, interaction: discord.Interaction, kind: str | None) -> None:
    """Open the person's private panel (`/report` and both buttons come here), already on `kind` if given."""
    user_id = interaction.user.id
    # The updater is about to swap the bot: a new draft would be lost, so ask them to retry.
    # Someone already writing a report carries on (the updater waits for those).
    if is_draining() and user_id not in bot.report_panels:
        await interaction.response.send_message(UPDATING, ephemeral=True)
        return
    # Every panel holds a screenshot in memory, so only a few people can write at once.
    if not bot.report_panels.has_room_for(user_id):
        await interaction.response.send_message(BUSY, ephemeral=True)
        return
    # One draft per person: starting again picks up where they left off.
    previous = bot.report_panels.get(user_id)
    draft = previous.replace() if previous else None
    panel = ReportPanel(bot, user_id, draft)
    panel.is_staff = is_staff(interaction.user)  # staff are not held to the daily limit
    if kind:
        panel.draft.kind = kind
        panel.render()
    bot.report_panels[user_id] = panel
    panel.start(interaction)  # the idle clock; an unsent panel simply expires
    file = panel.screenshot_file()
    await interaction.response.send_message(
        view=panel, ephemeral=True, files=[file] if file else discord.utils.MISSING
    )


class EntryButton(discord.ui.DynamicItem[discord.ui.Button], template=ENTRY_TEMPLATE):
    def __init__(self, kind: str) -> None:
        bug = kind == BUG
        super().__init__(
            discord.ui.Button(
                label="Report a bug" if bug else "Suggest something",
                emoji="🐞" if bug else "💡",
                style=discord.ButtonStyle.primary,
                custom_id=f"report:start:{kind}",
            )
        )
        self.kind = kind

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /
    ) -> EntryButton:
        return cls(match["kind"])

    async def callback(self, interaction: discord.Interaction) -> None:
        await open_report_panel(interaction.client, interaction, self.kind)


def entry_view() -> discord.ui.LayoutView:
    """Three cards, like the server's welcome channel: about the bot, links, and the buttons on their own."""
    view = discord.ui.LayoutView(timeout=None)
    grey = discord.Color.light_grey()
    roomy = discord.SeparatorSpacing.large
    view.add_item(discord.ui.Container(discord.ui.TextDisplay(ABOUT), accent_color=grey))
    view.add_item(discord.ui.Container(discord.ui.TextDisplay(LINKS), accent_color=grey))
    view.add_item(
        discord.ui.Container(
            discord.ui.TextDisplay(MAKE),
            discord.ui.Separator(spacing=roomy),
            discord.ui.ActionRow(EntryButton(BUG), EntryButton(SUGGESTION)),
            discord.ui.Separator(spacing=roomy, visible=False),
            accent_color=discord.Color.blurple(),
        )
    )
    return view


def register_entry_commands(bot: FeedbackBot) -> None:
    @bot.tree.command(name="post-report-panel", description="Post the report buttons in a channel")
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @app_commands.describe(channel="A channel nobody else can type in")
    async def post_report_panel(interaction: discord.Interaction, channel: discord.TextChannel) -> None:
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
        async with bot.pool.connection() as conn:
            cards_channel = await repo.get_report_channel(conn)
        if channel.id == cards_channel:
            await interaction.response.send_message(
                f"{channel.mention} is where report cards go, so the public buttons can't go there. "
                "Pick a different channel.",
                ephemeral=True,
            )
            return
        try:
            await channel.send(view=entry_view(), allowed_mentions=NO_PINGS)
        except discord.HTTPException:
            await interaction.response.send_message(
                f"I couldn't post in {channel.mention}. Check my permissions there and try again.",
                ephemeral=True,
            )
            return
        note = ""
        if channel.permissions_for(channel.guild.default_role).send_messages:
            note = (
                "\n**Note:** everyone can still send messages in that channel. To lock it, turn off "
                "Send Messages for @everyone there (my own permission stays on)."
            )
        await interaction.response.send_message(
            f"Posted the report buttons in {channel.mention}.{note}", ephemeral=True
        )
