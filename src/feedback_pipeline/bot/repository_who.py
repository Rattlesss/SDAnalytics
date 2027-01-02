"""The one question that reads a reporter's ID back: who sent this card's report?"""

from __future__ import annotations

from psycopg import AsyncConnection


async def reporter_of_card(
    conn: AsyncConnection, report_id: int, channel_id: int, message_id: int
) -> tuple[int | None] | None:
    """None unless that exact message is that report's card; otherwise a 1-tuple holding the reporter's
    Discord ID, or None inside it once the ID has been removed (purge or /forget-me)."""
    row = await (
        await conn.execute(
            """SELECT rp.discord_uid
                 FROM report_cards c
                 JOIN reports r ON r.id = c.report_id
                 LEFT JOIN reporters rp ON rp.id = r.reporter_id
                WHERE c.report_id = %s AND c.channel_id = %s AND c.message_id = %s""",
            (report_id, channel_id, message_id),
        )
    ).fetchone()
    return None if row is None else (row[0],)
