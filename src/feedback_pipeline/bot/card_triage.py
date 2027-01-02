"""Approve, Deny and Undo on a staff card.

A report starts as `new`. Approve makes it `triaged` (it reaches the dashboard), Deny makes it `invalid`
(it never does), and Undo puts either back to `new`. Like the Full report button, everything a button
needs is in its id (`card:deny:12`), so it keeps working after a restart. Only staff (Ban Members) may
press them, the change is one conditional `UPDATE` so two people pressing at once can't overwrite each
other, and the reporter is never read or shown.
"""

from __future__ import annotations

import re

import discord

from . import repository as repo
from .access import NOT_STAFF, is_staff

TRIAGE_TEMPLATE = r"card:(?P<act>approve|deny|undo):(?P<id>[0-9]+)"
GONE = "This card no longer matches a saved report, so it can't be changed."

# act: (label, emoji, style, statuses it may start from, status it leads to)
ACTIONS = {
    "approve": ("Approve", "✅", discord.ButtonStyle.success, ("new",), "triaged"),
    "deny": ("Deny", "⛔", discord.ButtonStyle.danger, ("new",), "invalid"),
    "undo": ("Undo", "↩️", discord.ButtonStyle.secondary, ("triaged", "invalid"), "new"),
}
NOTES = {
    "new": "-# ⏳ Awaiting triage",
    "triaged": "-# ✅ Approved: this report goes to the dashboard.",
    "invalid": "-# ⛔ Denied: this report stays off the dashboard.",
}
BUTTONS_FOR = {"new": ("approve", "deny"), "triaged": ("undo",), "invalid": ("undo",)}


def status_note(status: str) -> str | None:
    """A line for the card, or None for a report in a stage this feature doesn't manage."""
    return NOTES.get(status)


def triage_buttons(report_id: int, status: str) -> list[discord.ui.Item]:
    return [TriageButton(act, report_id) for act in BUTTONS_FOR.get(status, ())]


class TriageButton(discord.ui.DynamicItem[discord.ui.Button], template=TRIAGE_TEMPLATE):
    def __init__(self, act: str, report_id: int) -> None:
        label, emoji, style, _, _ = ACTIONS[act]
        super().__init__(
            discord.ui.Button(label=label, emoji=emoji, style=style, custom_id=f"card:{act}:{report_id}")
        )
        self.act, self.report_id = act, report_id

    @classmethod
    async def from_custom_id(
        cls, interaction: discord.Interaction, item: discord.ui.Item, match: re.Match[str], /
    ) -> TriageButton:
        return cls(match["act"], int(match["id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        if not is_staff(interaction.user):
            await interaction.response.send_message(NOT_STAFF, ephemeral=True)
            return
        if interaction.message is None or interaction.channel_id is None:
            await interaction.response.send_message(GONE, ephemeral=True)
            return
        _, _, _, allowed_from, to = ACTIONS[self.act]
        async with interaction.client.pool.connection() as conn:  # type: ignore[attr-defined]
            card = await repo.card_on_message(
                conn, self.report_id, interaction.channel_id, interaction.message.id
            )
            if card is not None:
                await repo.set_status(conn, self.report_id, to, allowed_from)
        if card is None:
            await interaction.response.send_message(GONE, ephemeral=True)
            return
        # Imported here because card_toggle draws these buttons, so it imports this module.
        from .card_toggle import redraw_card

        await redraw_card(interaction, self.report_id)  # back to the short view
