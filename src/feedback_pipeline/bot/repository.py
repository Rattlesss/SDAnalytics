"""Database access for the bot. Plain SQL, no Discord code in here, so it can be tested alone.

All functions take an open psycopg AsyncConnection. The caller decides the transaction.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from psycopg import AsyncConnection


@dataclass(frozen=True)
class Option:
    id: int
    name: str


@dataclass
class ReferenceData:
    """Dropdown options, cached in memory so autocomplete doesn't hit the database
    on every keystroke (keeps load low on a free-tier database)."""

    bug_types: list[Option] = field(default_factory=list)
    systems: list[Option] = field(default_factory=list)
    locations: list[Option] = field(default_factory=list)
    platforms: list[Option] = field(default_factory=list)
    versions: list[Option] = field(default_factory=list)

    def get(self, kind: str, option_id: int) -> Option | None:
        return next((o for o in getattr(self, kind) if o.id == option_id), None)


async def _options(conn: AsyncConnection, sql: str) -> list[Option]:
    rows = await (await conn.execute(sql)).fetchall()
    return [Option(r[0], r[1]) for r in rows]


async def load_reference_data(conn: AsyncConnection) -> ReferenceData:
    return ReferenceData(
        bug_types=await _options(conn, "SELECT id, name FROM bug_types ORDER BY id"),
        systems=await _options(conn, "SELECT id, name FROM systems WHERE retired_in IS NULL ORDER BY name"),
        locations=await _options(
            conn, "SELECT id, name FROM locations WHERE retired_in IS NULL ORDER BY name"
        ),
        # Unsupported platforms are still selectable; the dashboard can filter them.
        platforms=await _options(conn, "SELECT id, name FROM platforms ORDER BY id"),
        # Newest supported version first.
        versions=await _options(
            conn,
            "SELECT id, label FROM versions WHERE supported ORDER BY released_on DESC NULLS LAST, id DESC",
        ),
    )


async def get_or_create_reporter(conn: AsyncConnection, discord_uid: int) -> int:
    row = await (
        await conn.execute(
            """INSERT INTO reporters (discord_uid) VALUES (%s)
               ON CONFLICT (discord_uid) DO UPDATE SET discord_uid = EXCLUDED.discord_uid
               RETURNING id""",
            (discord_uid,),
        )
    ).fetchone()
    if row is None:
        raise RuntimeError("INSERT ... RETURNING returned no row")
    return row[0]


@dataclass(frozen=True)
class NewBug:
    title: str
    description: str
    bug_type_id: int
    system_id: int | None = None
    location_id: int | None = None
    platform_id: int | None = None
    version_id: int | None = None
    steps_to_reproduce: str | None = None
    expected_behaviour: str | None = None
    actual_behaviour: str | None = None


async def create_bug(conn: AsyncConnection, discord_uid: int, bug: NewBug) -> int:
    """Insert a bug report (and its reporter if new). Returns the report id."""
    reporter_id = await get_or_create_reporter(conn, discord_uid)
    row = await (
        await conn.execute(
            """INSERT INTO reports (
                   kind, title, description, bug_type_id, system_id, location_id,
                   platform_id, version_id, steps_to_reproduce, expected_behaviour,
                   actual_behaviour, reporter_id)
               VALUES ('bug', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               RETURNING id""",
            (
                bug.title,
                bug.description,
                bug.bug_type_id,
                bug.system_id,
                bug.location_id,
                bug.platform_id,
                bug.version_id,
                bug.steps_to_reproduce,
                bug.expected_behaviour,
                bug.actual_behaviour,
                reporter_id,
            ),
        )
    ).fetchone()
    if row is None:
        raise RuntimeError("INSERT ... RETURNING returned no row")
    return row[0]


async def add_attachment(
    conn: AsyncConnection,
    report_id: int,
    channel_id: int,
    message_id: int,
    filename: str,
    content_type: str,
    size_bytes: int,
) -> None:
    await conn.execute(
        """INSERT INTO attachments
               (report_id, discord_channel_id, discord_message_id, filename, content_type, size_bytes)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (report_id, channel_id, message_id, filename, content_type, size_bytes),
    )


# --- report cards -------------------------------------------------------------


async def set_report_channel(conn: AsyncConnection, channel_id: int) -> None:
    await conn.execute(
        """INSERT INTO report_channel (channel_id) VALUES (%s)
           ON CONFLICT (id) DO UPDATE SET channel_id = EXCLUDED.channel_id, updated_at = now()""",
        (channel_id,),
    )


async def get_report_channel(conn: AsyncConnection) -> int | None:
    row = await (await conn.execute("SELECT channel_id FROM report_channel")).fetchone()
    return row[0] if row else None


async def add_report_card(conn: AsyncConnection, report_id: int, channel_id: int, message_id: int) -> None:
    await conn.execute(
        """INSERT INTO report_cards (report_id, channel_id, message_id) VALUES (%s, %s, %s)
           ON CONFLICT (report_id, channel_id) DO UPDATE SET message_id = EXCLUDED.message_id""",
        (report_id, channel_id, message_id),
    )


async def has_report_card(conn: AsyncConnection, report_id: int, channel_id: int) -> bool:
    row = await (
        await conn.execute(
            "SELECT 1 FROM report_cards WHERE report_id = %s AND channel_id = %s", (report_id, channel_id)
        )
    ).fetchone()
    return row is not None


@dataclass(frozen=True)
class MissingCard:
    report_id: int
    bug: NewBug
    created_at: datetime
    screenshot_at: tuple[int, int] | None  # (channel id, message id) of an earlier post


async def bugs_missing_card(conn: AsyncConnection, channel_id: int) -> list[MissingCard]:
    """Bug reports with no card in this channel, oldest first."""
    rows = await (
        await conn.execute(
            """SELECT b.id, b.title, b.description, b.bug_type_id, b.system_id, b.location_id,
                      b.platform_id, b.version_id, b.steps_to_reproduce, b.expected_behaviour,
                      b.actual_behaviour, b.created_at, a.discord_channel_id, a.discord_message_id
                 FROM bugs b
                 LEFT JOIN attachments a ON a.report_id = b.id AND a.deleted_at IS NULL
                WHERE NOT EXISTS (SELECT 1 FROM report_cards c
                                   WHERE c.report_id = b.id AND c.channel_id = %s)
                ORDER BY b.id""",
            (channel_id,),
        )
    ).fetchall()
    return [MissingCard(r[0], NewBug(*r[1:11]), r[11], (r[12], r[13]) if r[12] else None) for r in rows]


async def load_all_names(conn: AsyncConnection) -> ReferenceData:
    """Every option, including retired and unsupported ones, for labelling old reports."""
    return ReferenceData(
        bug_types=await _options(conn, "SELECT id, name FROM bug_types"),
        systems=await _options(conn, "SELECT id, name FROM systems"),
        locations=await _options(conn, "SELECT id, name FROM locations"),
        platforms=await _options(conn, "SELECT id, name FROM platforms"),
        versions=await _options(conn, "SELECT id, label FROM versions"),
    )
