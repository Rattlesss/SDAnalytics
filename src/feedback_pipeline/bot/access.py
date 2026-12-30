"""Who may run which slash command.

Discord's own "default permissions" only choose who sees a command at first, and a server admin can
change them in Integrations settings. So the bot checks for itself, on every command: only the
commands listed here are open to everyone, and anything else needs the Ban Members permission
(moderators and above; administrators have every permission). A command added later is therefore
staff-only until someone lists it on purpose.
"""

from __future__ import annotations

import discord
from discord import app_commands

# The commands players use, and they only ever act on the person who runs them. Reporting itself is
# done with the buttons (report_entry.py); `/report` is kept for staff.
PUBLIC_COMMANDS = frozenset({"my-data", "forget-me"})
NOT_STAFF = "Only staff can use this command."


def is_staff(user: object) -> bool:
    """Moderators and above: anyone with Ban Members (administrators and the owner have every permission)."""
    permissions = getattr(user, "guild_permissions", None)
    return permissions is not None and permissions.ban_members


class StaffTree(app_commands.CommandTree):
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        command = interaction.command
        if command is not None and command.qualified_name in PUBLIC_COMMANDS:
            return True
        if command is not None and is_staff(interaction.user):
            return True
        await interaction.response.send_message(NOT_STAFF, ephemeral=True)
        return False
