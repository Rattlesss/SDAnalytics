"""Deleting denied reports for good, 72 hours after staff denied them.

The bot removes the Discord messages first (the card and the screenshot), then the database rows. If a
message cannot be deleted (missing permission, or Discord is down) its report is left alone and tried again on
the next run, so text is never deleted from the database while a copy is still sitting in the staff channel.
A message that is already gone counts as deleted.
"""

from __future__ import annotations

import logging

import discord

from . import repository_denied as denied

log = logging.getLogger("feedback_bot")

DENIED_RETENTION_HOURS = 72  # the same number, in words, as PRIVACY.md and DEPLOY.md
BATCH = 50  # reports per run; the run repeats every 30 minutes


async def _message_is_gone(bot, channel_id: int, message_id: int) -> bool:
    try:
        await bot.get_partial_messageable(channel_id).get_partial_message(message_id).delete()
    except discord.NotFound:
        return True
    except discord.HTTPException:
        return False
    return True


async def purge_denied(bot) -> int:
    """One run: returns how many denied reports were deleted."""
    async with bot.pool.connection() as conn:
        due = await denied.denied_due(conn, DENIED_RETENTION_HOURS, BATCH)
    clear = []
    for report in due:
        results = [await _message_is_gone(bot, channel, message) for channel, message in report.messages]
        if all(results):
            clear.append(report.report_id)
        else:
            log.warning("a denied report's Discord message could not be deleted; it will be tried again")
    if not clear:
        return 0
    async with bot.pool.connection() as conn:
        return await denied.delete_denied(conn, clear, DENIED_RETENTION_HOURS)
