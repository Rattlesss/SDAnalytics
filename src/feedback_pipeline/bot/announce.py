"""Posting release notes: what runs after each update, and what /backfill-changelog shares with it.

The post comes from the new version after it has started, so seeing it is proof the update landed.
Posting is deliberately boring: one message per version, oldest first, never pinging anyone, and
a failure is logged (never with IDs) and retried at the next run.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord

from . import changelog
from . import repository as repo

if TYPE_CHECKING:
    from .__main__ import FeedbackBot

log = logging.getLogger("feedback_bot")

MAX_PER_RUN = 5  # a burst of releases never floods the channel; the rest follow at the next run
BACKFILL_LIMIT = 30  # per /backfill-changelog, well inside Discord's time limit for a reply


async def target(bot: FeedbackBot) -> tuple[repo.ChangelogChannel, discord.abc.Messageable] | None:
    """The chosen channel (and where to post in it), or None if none is set or it can't be reached."""
    async with bot.pool.connection() as conn:
        setting = await repo.get_changelog_channel(conn)
    if setting is None:
        return None
    try:
        channel = bot.get_channel(setting.channel_id) or await bot.fetch_channel(setting.channel_id)
    except discord.HTTPException as problem:
        log.warning("changelog channel unavailable (HTTP %s)", problem.status)
        return None
    return setting, channel  # type: ignore[return-value]  # /set-changelog-channel only accepts text channels


async def post_entries(bot: FeedbackBot, channel, entries: list[changelog.Entry]) -> int:
    """Post each entry once, in the order given. Stops at the first refusal; returns how many went out."""
    posted = 0
    for entry in entries:
        async with bot.changelog_lock:  # the announcer and /backfill-changelog never post one twice
            async with bot.pool.connection() as conn:
                if entry.label in await repo.posted_versions(conn, channel.id):
                    continue
            try:
                message = await channel.send(entry.text, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException as problem:
                log.warning("changelog post failed (HTTP %s)", problem.status)
                break
            async with bot.pool.connection() as conn:
                await repo.record_changelog_post(conn, channel.id, entry.label, message.id)
        posted += 1
    return posted


async def announce_new(bot: FeedbackBot) -> int:
    """Post releases newer than where the channel was set up. Returns how many were posted."""
    found = await target(bot)
    if found is None:
        return 0
    setting, channel = found
    entries = changelog.load_entries()
    async with bot.pool.connection() as conn:
        posted = await repo.posted_versions(conn, setting.channel_id)
    todo = changelog.to_announce(entries, setting.announce_after, posted)[:MAX_PER_RUN]
    return await post_entries(bot, channel, todo)
