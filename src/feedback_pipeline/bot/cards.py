"""Cleaning screenshots and posting report cards to the staff channel.

Kept apart from the panel so it can be tested without Discord.
"""

from __future__ import annotations

import asyncio
import io
import logging

import discord

from . import repository as repo
from .card_toggle import card_view
from .images import BadImage, convert_image
from .validation import check_image, safe_image_filename

log = logging.getLogger("feedback_bot")

# Decoding pictures takes memory; do one at a time on the small server.
_converting = asyncio.Semaphore(1)

SCREENSHOT_LOST = "Your report was saved, but the screenshot couldn't be posted."


async def clean_screenshot(attachment) -> tuple[bytes, str]:
    """Download an uploaded file and re-save it as a clean PNG or JPEG.
    Only real pictures get through, and all hidden metadata is dropped.
    Returns (image bytes, content type). Raises BadImage with a message for the user."""
    problem = check_image(attachment.content_type, attachment.size)
    if problem:
        raise BadImage(problem)
    data = await attachment.read()
    async with _converting:
        # In a thread, so the bot keeps responding while it works.
        return await asyncio.to_thread(convert_image, data)


async def post_report_card(
    bot, report_id: int, report: repo.NewReport, screenshot: tuple[bytes, str] | None
) -> str:
    """Post the report card (and cleaned screenshot) to the report channel.

    The report is already saved, so failures here are logged, not fatal: a card that
    fails to post can be recovered with /backfill, its screenshot can't.
    Returns a note for the user ("" if all went well)."""
    lost = SCREENSHOT_LOST if screenshot else ""
    file = None
    if screenshot:
        data, image_type = screenshot
        file = discord.File(io.BytesIO(data), filename=safe_image_filename(report_id, image_type))

    async with bot.posting:
        try:
            channel = await bot.report_channel()
            if channel is None:
                log.warning(
                    "report #%s: no report channel; run /set-report-channel then /backfill", report_id
                )
                return lost
            message = await channel.send(
                view=card_view(report_id, report, bot.ref, file.filename if file else None),
                file=file or discord.utils.MISSING,
                # Player text is escaped already; this makes sure it can never ping.
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except Exception:
            log.exception("posting report #%s to report channel failed", report_id)
            return lost

        try:
            async with bot.pool.connection() as conn:
                await repo.add_report_card(conn, report_id, message.channel.id, message.id)
                if file:
                    await repo.add_attachment(
                        conn,
                        report_id,
                        message.channel.id,
                        message.id,
                        # Use the name we sent: when an image is shown inside the
                        # card, Discord doesn't list it in message.attachments.
                        file.filename,
                        image_type,  # type and size of the cleaned copy
                        len(data),
                    )
        except Exception:
            log.exception("recording card for report #%s failed", report_id)
            return lost
    return ""
