"""The Full report / Collapse button on a staff card.

Everything the button needs is in its id (`card:open:12`), so it keeps working after a restart and the
bot keeps nothing per card. A click reads that one report back and redraws the card in place. The
reporter is never read: a card must not be able to show who wrote it.
"""

from __future__ import annotations

import re
from datetime import datetime

import discord

from . import repository as repo
from .card_triage import status_note, triage_buttons
from .card_who import WhoButton
from .staff import report_card

CARD_TOGGLE_TEMPLATE = r"card:(?P<mode>open|close):(?P<id>[0-9]+)"
GONE = "This card no longer matches a saved report, so it can't be changed."


def card_view(
    report_id: int,
    report: repo.NewReport,
    ref: repo.ReferenceData,
    image_filename: str | None = None,
    *,
    expanded: bool = False,
    reported_at: datetime | None = None,
    screenshot_link: str | None = None,
    status: str = "new",
) -> discord.ui.LayoutView:
    """A staff card with its buttons: short by default, with a way to open it, and Approve / Deny / Undo."""
    return report_card(
        report_id,
        report,
        ref,
        image_filename,
        reported_at=reported_at,
        screenshot_link=screenshot_link,
        expanded=expanded,
        buttons=[
            CardToggle("close" if expanded else "open", report_id),
            *triage_buttons(report_id, status),
            *([WhoButton(report_id)] if expanded else []),
        ],
        status_note=status_note(status),
    )


class CardToggle(discord.ui.DynamicItem[discord.ui.Button], template=CARD_TOGGLE_TEMPLATE):
    def __init__(self, mode: str, report_id: int) -> None:
        opening = mode == "open"
        super().__init__(
            discord.ui.Button(
                label="Full report" if opening else "Collapse",
                emoji="📖" if opening else "📕",
                custom_id=f"card:{mode}:{report_id}",
            )
        )
        self.mode, self.report_id = mode, report_id

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /
    ) -> CardToggle:
        return cls(match["mode"], int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        await redraw_card(interaction, self.report_id, expanded=self.mode == "open")


async def redraw_card(interaction: discord.Interaction, report_id: int, *, expanded: bool = False) -> None:
    """Read the report back and redraw the card where it stands, short or full."""
    bot = interaction.client
    if interaction.message is None or interaction.channel_id is None:
        await interaction.response.send_message(GONE, ephemeral=True)
        return
    message_id, channel_id = interaction.message.id, interaction.channel_id
    async with bot.pool.connection() as conn:  # type: ignore[attr-defined]
        stored = await repo.card_on_message(conn, report_id, channel_id, message_id)
        if stored is not None:
            names = await repo.load_all_names(conn)
    if stored is None:
        await interaction.response.send_message(GONE, ephemeral=True)
        return
    shot = stored.screenshot
    here = shot is not None and (shot.channel_id, shot.message_id) == (channel_id, message_id)
    link = (
        f"https://discord.com/channels/{interaction.guild_id}/{shot.channel_id}/{shot.message_id}"
        if shot and not here
        else None
    )
    view = card_view(
        report_id,
        stored.report,
        names,
        shot.filename if shot and here else None,
        expanded=expanded,
        reported_at=stored.created_at,
        screenshot_link=link,
        status=stored.status,
    )
    await interaction.response.edit_message(view=view)
