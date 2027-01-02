"""The SQL for deleting denied reports, kept apart from repository.py so that file stays a readable size."""

from __future__ import annotations

from dataclasses import dataclass

from psycopg import AsyncConnection


@dataclass(frozen=True)
class DeniedReport:
    report_id: int
    messages: tuple[tuple[int, int], ...]  # (channel id, message id) of its cards and screenshot, each once


async def denied_due(conn: AsyncConnection, hours: int, limit: int) -> list[DeniedReport]:
    """Reports denied more than `hours` ago, oldest first, with the Discord messages that show them."""
    rows = await (
        await conn.execute(
            """SELECT r.id, c.channel_id, c.message_id, a.discord_channel_id, a.discord_message_id
                 FROM (SELECT id FROM reports
                        WHERE status = 'invalid' AND resolved_at < now() - make_interval(hours => %s)
                        ORDER BY id LIMIT %s) r
                 LEFT JOIN report_cards c ON c.report_id = r.id
                 LEFT JOIN attachments a ON a.report_id = r.id
                ORDER BY r.id""",
            (hours, limit),
        )
    ).fetchall()
    found: dict[int, set[tuple[int, int]]] = {}
    for report_id, card_channel, card_message, shot_channel, shot_message in rows:
        messages = found.setdefault(report_id, set())
        if card_channel is not None:
            messages.add((card_channel, card_message))
        if shot_channel is not None:
            messages.add((shot_channel, shot_message))
    return [DeniedReport(report_id, tuple(sorted(messages))) for report_id, messages in found.items()]


async def delete_denied(conn: AsyncConnection, report_ids: list[int], hours: int) -> int:
    """Delete these reports if, and only if, the database agrees they are old denials. Returns the count."""
    row = await (
        await conn.execute(
            "SELECT delete_denied_reports(%s, make_interval(hours => %s))", (report_ids, hours)
        )
    ).fetchone()
    return row[0] if row else 0
