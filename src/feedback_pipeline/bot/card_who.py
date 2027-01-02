"""The Who sent this? button on a full report.

It answers a moderator (Ban Members) privately, in a message only they can see, with the reporter shown as a
Discord mention. Nothing is written to the card or any channel, nothing is logged, and the bot keeps no
record of who asked. The mention is silent, so nobody is pinged. Once the reporter's ID has been removed
(the purge, or `/forget-me`) there is nobody to show. Like the other card buttons, everything it needs is in
its id (`card:who:12`), so it keeps working after a restart.
"""

from __future__ import annotations

import re

import discord

from .access import NOT_STAFF, is_staff
from .repository_who import reporter_of_card

WHO_TEMPLATE = r"card:who:(?P<id>[0-9]+)"
GONE = "This card no longer matches a saved report, so it can't be looked up."
NOBODY = "Nobody is linked to this report any more: the reporter's ID has been removed."
SILENT = discord.AllowedMentions.none()


class WhoButton(discord.ui.DynamicItem[discord.ui.Button], template=WHO_TEMPLATE):
    def __init__(self, report_id: int) -> None:
        super().__init__(
            discord.ui.Button(
                label="Who sent this?",
                emoji="👤",
                custom_id=f"card:who:{report_id}",
            )
        )
        self.report_id = report_id

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /
    ) -> WhoButton:
        return cls(int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        respond = interaction.response.send_message
        if not is_staff(interaction.user):
            await respond(NOT_STAFF, ephemeral=True)
            return
        if interaction.message is None or interaction.channel_id is None:
            await respond(GONE, ephemeral=True)
            return
        async with interaction.client.pool.connection() as conn:  # type: ignore[attr-defined]
            found = await reporter_of_card(
                conn, self.report_id, interaction.channel_id, interaction.message.id
            )
        if found is None:
            await respond(GONE, ephemeral=True)
        elif found[0] is None:
            await respond(NOBODY, ephemeral=True)
        else:
            await respond(
                f"Sent by <@{found[0]}>. Only you can see this.", ephemeral=True, allowed_mentions=SILENT
            )
