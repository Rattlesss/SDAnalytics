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
    group: str | None = None  # only places have one: civilian, military or survivor
    supported: bool = True  # only platforms can be unsupported (still selectable, marked on the form)


@dataclass
class ReferenceData:
    """Dropdown options, cached in memory so autocomplete doesn't hit the database
    on every keystroke (keeps load low on a free-tier database)."""

    bug_types: list[Option] = field(default_factory=list)
    systems: list[Option] = field(default_factory=list)
    locations: list[Option] = field(default_factory=list)
    platforms: list[Option] = field(default_factory=list)
    versions: list[Option] = field(default_factory=list)
    # A fixed yes/no question, not a table. The ids 1 and 0 are what the form stores.
    used_mods: list[Option] = field(default_factory=lambda: [Option(1, "Yes"), Option(0, "No")])

    def get(self, kind: str, option_id: int) -> Option | None:
        return next((o for o in getattr(self, kind) if o.id == option_id), None)


async def _options(conn: AsyncConnection, sql: str) -> list[Option]:
    rows = await (await conn.execute(sql)).fetchall()
    return [Option(*r) for r in rows]


def sorted_options(options: list[Option]) -> list[Option]:
    """A to Z ignoring capitals, with "Other" always last."""
    return sorted(options, key=lambda o: (o.name.lower() == "other", o.name.lower()))


async def load_reference_data(conn: AsyncConnection) -> ReferenceData:
    """What the form offers: only choices that are still `active`, in the order people read them."""

    return ReferenceData(
        bug_types=sorted_options(await _options(conn, "SELECT id, name FROM bug_types WHERE active")),
        systems=sorted_options(await _options(conn, "SELECT id, name FROM systems WHERE active")),
        locations=sorted_options(
            await _options(conn, "SELECT id, name, category FROM locations WHERE active")
        ),
        platforms=await _options(
            conn,
            "SELECT id, name, NULL, supported FROM platforms WHERE active ORDER BY position, id",
        ),
        # Newest version first: that is the one most reports are about.
        versions=await _options(
            conn,
            "SELECT id, label FROM versions WHERE active ORDER BY released_on DESC NULLS LAST, id DESC",
        ),
    )


def _returned_id(row: tuple | None) -> int:
    """The id from an INSERT ... RETURNING row. A missing row means something is badly wrong."""
    if row is None:
        raise RuntimeError("the database returned no row for an INSERT ... RETURNING")
    return row[0]


async def get_or_create_reporter(conn: AsyncConnection, discord_uid: int) -> int:
    row = await (
        await conn.execute(
            """INSERT INTO reporters (discord_uid) VALUES (%s)
               ON CONFLICT (discord_uid) DO UPDATE SET discord_uid = EXCLUDED.discord_uid
               RETURNING id""",
            (discord_uid,),
        )
    ).fetchone()
    return _returned_id(row)


@dataclass(frozen=True)
class MyReport:
    report_id: int
    kind: str
    title: str
    status: str
    created_at: datetime


async def reports_of(conn: AsyncConnection, discord_uid: int) -> list[MyReport]:
    """Reports still linked to this person, newest first. Only theirs: the lookup is by their own ID."""
    rows = await (
        await conn.execute(
            """SELECT r.id, r.kind::text, r.title, r.status::text, r.created_at
                 FROM reports r JOIN reporters p ON p.id = r.reporter_id
                WHERE p.discord_uid = %s
                ORDER BY r.id DESC""",
            (discord_uid,),
        )
    ).fetchall()
    return [MyReport(*row) for row in rows]


async def forget_reporter(conn: AsyncConnection, discord_uid: int) -> int | None:
    """Delete the person's ID. Their reports stay, unlinked (reports.reporter_id is ON DELETE SET NULL).

    Returns how many reports were unlinked, or None if no ID was stored."""
    row = await (
        await conn.execute(
            """WITH gone AS (DELETE FROM reporters WHERE discord_uid = %s RETURNING id)
               SELECT (SELECT count(*) FROM reports WHERE reporter_id IN (SELECT id FROM gone)),
                      EXISTS (SELECT 1 FROM gone)""",
            (discord_uid,),
        )
    ).fetchone()
    return row[0] if row and row[1] else None


async def daily_limit_until(
    conn: AsyncConnection, discord_uid: int, limit: int, window_hours: int
) -> datetime | None:
    """When this person may send again, or None if they are under the limit.

    Counts their saved reports (the link from a report to its reporter is already stored), so the limit
    needs no extra data and survives a restart. The answer is when the `limit`-th newest report ages out.
    """
    row = await (
        await conn.execute(
            """SELECT r.created_at + make_interval(hours => %s)
                 FROM reports r JOIN reporters p ON p.id = r.reporter_id
                WHERE p.discord_uid = %s AND r.created_at > now() - make_interval(hours => %s)
                ORDER BY r.created_at DESC OFFSET %s LIMIT 1""",
            (window_hours, discord_uid, window_hours, limit - 1),
        )
    ).fetchone()
    return row[0] if row else None


@dataclass(frozen=True)
class NewReport:
    """A bug report or a suggestion, ready to save. Suggestions leave the bug-only
    fields (type, platform, steps, expected, actual) empty; the schema enforces it."""

    title: str
    description: str
    kind: str = "bug"  # 'bug' or 'suggestion'
    bug_type_id: int | None = None
    system_id: int | None = None
    location_id: int | None = None
    platform_id: int | None = None
    version_id: int | None = None
    steps_to_reproduce: str | None = None
    expected_behavior: str | None = None
    actual_behavior: str | None = None
    used_mods: bool | None = None  # bugs only


async def create_report(conn: AsyncConnection, discord_uid: int, report: NewReport) -> int:
    """Insert a report (and its reporter if new). Returns the report id."""
    reporter_id = await get_or_create_reporter(conn, discord_uid)
    row = await (
        await conn.execute(
            """INSERT INTO reports (
                   kind, title, description, bug_type_id, system_id, location_id,
                   platform_id, version_id, steps_to_reproduce, expected_behavior,
                   actual_behavior, used_mods, reporter_id)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               RETURNING id""",
            (
                report.kind,
                report.title,
                report.description,
                report.bug_type_id,
                report.system_id,
                report.location_id,
                report.platform_id,
                report.version_id,
                report.steps_to_reproduce,
                report.expected_behavior,
                report.actual_behavior,
                report.used_mods,
                reporter_id,
            ),
        )
    ).fetchone()
    return _returned_id(row)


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


@dataclass(frozen=True)
class ChangelogChannel:
    channel_id: int
    announce_after: str  # the version the bot was running when this channel was chosen


async def set_changelog_channel(conn: AsyncConnection, channel_id: int, current_version: str) -> None:
    """Choose the channel. Choosing the same one again keeps its starting point; a new one starts now."""
    await conn.execute(
        """INSERT INTO changelog_channel (channel_id, announce_after) VALUES (%s, %s)
           ON CONFLICT (id) DO UPDATE SET
               announce_after = CASE WHEN changelog_channel.channel_id = EXCLUDED.channel_id
                                     THEN changelog_channel.announce_after
                                     ELSE EXCLUDED.announce_after END,
               channel_id = EXCLUDED.channel_id,
               updated_at = now()""",
        (channel_id, current_version),
    )


async def get_changelog_channel(conn: AsyncConnection) -> ChangelogChannel | None:
    row = await (await conn.execute("SELECT channel_id, announce_after FROM changelog_channel")).fetchone()
    return ChangelogChannel(row[0], row[1]) if row else None


async def posted_versions(conn: AsyncConnection, channel_id: int) -> set[str]:
    cursor = await conn.execute("SELECT version FROM changelog_posts WHERE channel_id = %s", (channel_id,))
    return {row[0] for row in await cursor.fetchall()}


async def record_changelog_post(
    conn: AsyncConnection, channel_id: int, version: str, message_id: int
) -> None:
    await conn.execute(
        """INSERT INTO changelog_posts (channel_id, version, message_id) VALUES (%s, %s, %s)
           ON CONFLICT (channel_id, version) DO UPDATE SET message_id = EXCLUDED.message_id""",
        (channel_id, version, message_id),
    )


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
class Screenshot:
    channel_id: int
    message_id: int
    filename: str


@dataclass(frozen=True)
class StoredCard:
    report: NewReport
    created_at: datetime
    screenshot: Screenshot | None
    status: str = "new"


async def card_on_message(
    conn: AsyncConnection, report_id: int, channel_id: int, message_id: int
) -> StoredCard | None:
    """The saved report behind a card, or None unless that exact message is that report's card."""
    row = await (
        await conn.execute(
            """SELECT r.title, r.description, r.kind::text, r.bug_type_id, r.system_id, r.location_id,
                      r.platform_id, r.version_id, r.steps_to_reproduce, r.expected_behavior,
                      r.actual_behavior, r.used_mods, r.created_at,
                      a.discord_channel_id, a.discord_message_id, a.filename, r.status::text
                 FROM report_cards c
                 JOIN reports r ON r.id = c.report_id
                 LEFT JOIN attachments a ON a.report_id = r.id AND a.deleted_at IS NULL
                WHERE c.report_id = %s AND c.channel_id = %s AND c.message_id = %s""",
            (report_id, channel_id, message_id),
        )
    ).fetchone()
    if row is None:
        return None
    return StoredCard(NewReport(*row[0:12]), row[12], Screenshot(*row[13:16]) if row[13] else None, row[16])


async def set_status(conn: AsyncConnection, report_id: int, to: str, allowed_from: tuple[str, ...]) -> bool:
    """Change a report's status, but only from one of `allowed_from`: two staff pressing at once can't
    overwrite each other. True if this call made the change."""
    row = await (
        await conn.execute(
            """UPDATE reports SET status = %s::report_status
                WHERE id = %s AND status = ANY(%s::report_status[]) RETURNING id""",
            (to, report_id, list(allowed_from)),
        )
    ).fetchone()
    return row is not None


@dataclass(frozen=True)
class MissingCard:
    report_id: int
    report: NewReport
    created_at: datetime
    screenshot_at: tuple[int, int] | None  # (channel id, message id) of an earlier post
    status: str = "new"


async def reports_missing_card(conn: AsyncConnection, channel_id: int) -> list[MissingCard]:
    """Reports (bugs and suggestions) with no card in this channel, oldest first."""
    rows = await (
        await conn.execute(
            """SELECT r.title, r.description, r.kind::text, r.bug_type_id, r.system_id, r.location_id,
                      r.platform_id, r.version_id, r.steps_to_reproduce, r.expected_behavior,
                      r.actual_behavior, r.used_mods, r.id, r.created_at,
                      a.discord_channel_id, a.discord_message_id, r.status::text
                 FROM reports r
                 LEFT JOIN attachments a ON a.report_id = r.id AND a.deleted_at IS NULL
                WHERE NOT EXISTS (SELECT 1 FROM report_cards c
                                   WHERE c.report_id = r.id AND c.channel_id = %s)
                ORDER BY r.id""",
            (channel_id,),
        )
    ).fetchall()
    return [
        MissingCard(r[12], NewReport(*r[0:12]), r[13], (r[14], r[15]) if r[14] else None, r[16]) for r in rows
    ]


async def load_all_names(conn: AsyncConnection) -> ReferenceData:
    """Every option, including retired and unsupported ones, for labelling old reports."""
    return ReferenceData(
        bug_types=await _options(conn, "SELECT id, name FROM bug_types"),
        systems=await _options(conn, "SELECT id, name FROM systems"),
        locations=await _options(conn, "SELECT id, name, category FROM locations"),
        platforms=await _options(conn, "SELECT id, name, NULL, supported FROM platforms"),
        versions=await _options(conn, "SELECT id, label FROM versions"),
    )
