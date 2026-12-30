"""/my-data and /forget-me: people see and delete their own data, with no staff involved.

Both answer only the person who asked (ephemeral), and look things up by their own Discord ID,
which is never logged or shown back.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord

from . import repository as repo
from .literal import literal_clip
from .report_panel import notice_view

if TYPE_CHECKING:
    from .__main__ import FeedbackBot

LIST_LIMIT = 15  # newest reports shown; keeps the reply well under Discord's 2,000 characters
CONFIRM_SECONDS = 120  # an unanswered question is dropped

NO_PINGS = discord.AllowedMentions.none()  # titles are user text: never turn them into pings

NOTHING = "I have nothing stored about you. (An ID is saved only when you submit a report.)"
KEPT = "Nothing was deleted."
ASK = (
    "## Delete my data?\n"
    "This removes your Discord user ID from the bot's database, so none of your reports can be linked to "
    "you again. The reports themselves stay, anonymously, so the community's bug history is kept. "
    "Anything you wrote or showed in a report (such as a name in a screenshot) is part of the report and "
    "stays; ask a moderator if you want a report or screenshot removed. This can't be undone. "
    "Backup copies are gone within 14 days. Any report draft you have open is discarded too."
)


def done_message(unlinked: int | None) -> str:
    if unlinked is None:
        return NOTHING
    noun = "report" if unlinked == 1 else "reports"
    return (
        f"Done. Your Discord user ID is deleted, and {unlinked} {noun} no longer link to you. "
        "Backup copies are gone within 14 days."
    )


def _title(title: str) -> str:
    return literal_clip(" ".join(title.split()), 60)


def my_data_message(reports: list[repo.MyReport]) -> str:
    if not reports:
        return NOTHING
    lines = [
        f"**{r.kind.capitalize()} #{r.report_id}** · {r.status.replace('_', ' ')} · "
        f"{r.created_at:%B} {r.created_at.day}, {r.created_at.year} · {_title(r.title)}"
        for r in reports[:LIST_LIMIT]
    ]
    older = len(reports) - LIST_LIMIT
    if older > 0:
        lines.append(f"…and {older} older.")
    return (
        "## Your data\n"
        "Your Discord user ID is stored, and linked to these reports. Staff never see the ID, only the "
        "report. It is deleted 7 days after a report is closed, or 180 days after your latest report. "
        "Use **/forget-me** to delete it now.\n" + "\n".join(lines)
    )


class ForgetView(discord.ui.LayoutView):
    """The confirmation step. Only the person who asked can press its buttons."""

    def __init__(self, bot: FeedbackBot, user_id: int):
        super().__init__(timeout=CONFIRM_SECONDS)
        self.bot, self.user_id = bot, user_id
        delete: discord.ui.Button[ForgetView] = discord.ui.Button(
            label="Delete my data", style=discord.ButtonStyle.danger
        )
        # No style given: discord.py's default is the neutral gray one (a test pins it).
        keep: discord.ui.Button[ForgetView] = discord.ui.Button(label="Keep it")
        delete.callback = self._delete  # type: ignore[method-assign]  # discord.py's documented way
        keep.callback = self._keep  # type: ignore[method-assign]
        self.add_item(discord.ui.Container(discord.ui.TextDisplay(ASK), discord.ui.ActionRow(delete, keep)))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.user_id

    async def _keep(self, interaction: discord.Interaction) -> None:
        self.stop()
        await interaction.response.edit_message(view=notice_view(KEPT))

    async def _delete(self, interaction: discord.Interaction) -> None:
        self.stop()
        async with self.bot.pool.connection() as conn:
            unlinked = await repo.forget_reporter(conn, self.user_id)
        # A half-written report would otherwise put the ID straight back when it is submitted.
        panel = self.bot.report_panels.get(self.user_id)
        if panel is not None:
            panel.discard()
        self.bot.last_submit.pop(self.user_id, None)
        await interaction.response.edit_message(view=notice_view(done_message(unlinked)))


def register_privacy_commands(bot: FeedbackBot) -> None:
    @bot.tree.command(name="my-data", description="See what the bot has stored about you")
    async def my_data(interaction: discord.Interaction) -> None:
        async with bot.pool.connection() as conn:
            reports = await repo.reports_of(conn, interaction.user.id)
        await interaction.response.send_message(
            my_data_message(reports), ephemeral=True, allowed_mentions=NO_PINGS
        )

    @bot.tree.command(name="forget-me", description="Delete your Discord user ID from the bot")
    async def forget_me(interaction: discord.Interaction) -> None:
        await interaction.response.send_message(view=ForgetView(bot, interaction.user.id), ephemeral=True)
