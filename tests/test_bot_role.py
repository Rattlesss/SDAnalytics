"""The bot's own database permissions: exactly what it needs, nothing more.

The bot used to connect as the database's superuser, so one bug (or one stolen password) could read,
change or delete anything. Now it connects as a login that belongs to `bot_rw`, and `bot_rw` can do
only what the bot's code actually does. This file is the list of what that is.

Every table, view, sequence and function must appear below, so adding one forces a decision about
whether the bot may touch it.
"""

from __future__ import annotations

import psycopg
import pytest

ROLE = "bot_rw"
READ, WRITE, UPSERT = {"SELECT"}, {"SELECT", "INSERT"}, {"SELECT", "INSERT", "UPDATE"}
FORGETTABLE = {"SELECT", "INSERT", "DELETE"}  # /forget-me removes a reporter, and only that
EVERY_PRIVILEGE = ["SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER"]

TABLES = {
    # Dropdown contents: read only.
    "bug_types": READ,
    "platforms": READ,
    "systems": READ,
    "locations": READ,
    "versions": READ,
    # What a report is made of: added, never changed or removed by the bot (the purge job does that).
    "reporters": FORGETTABLE,  # a reporter can be deleted by /forget-me
    "reports": WRITE,
    "attachments": WRITE,
    # Where things were posted: set up and moved by the bot.
    "report_cards": UPSERT,
    "report_channel": UPSERT,
    "changelog_channel": UPSERT,
    "changelog_posts": UPSERT,
    # Not the bot's business.
    "schema_migrations": set(),
    "bugs": set(),
    "suggestions": set(),
    "dashboard_reports": set(),
}
COLUMN_UPDATES = {
    ("reporters", "discord_uid"),  # the "insert or touch" on a returning user
    ("reports", "status"),  # Approve, Deny and Undo on a staff card, and nothing else about a report
}
SEQUENCES = {"reporters_id_seq", "reports_id_seq", "attachments_id_seq"}  # the ones for rows the bot adds
FUNCTIONS_THE_BOT_MAY_RUN = {
    "delete_denied_reports"
}  # the daily purge runs on the server, never from the bot


def scalar(db, sql, params=()):
    return db.execute(sql, params).fetchone()[0]


def as_bot(db, sql, params=()):
    """Run one statement as the bot's role, inside a savepoint so a refusal doesn't end the test."""
    db.execute(
        "SELECT 1"
    )  # open the outer transaction first: a savepoint inside it is undone by the rollback
    with db.transaction():
        db.execute(f"SET LOCAL ROLE {ROLE}")
        cursor = db.execute(sql, params)
        rows = cursor.fetchall() if cursor.description else []
        db.execute("RESET ROLE")
        return rows


# --- the list is complete and exact -----------------------------------------------------------------


def test_every_table_and_view_has_a_decision(db):
    existing = {
        r[0]
        for r in db.execute(
            "SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'v', 'p')"
        )
    }
    assert existing == set(TABLES)


@pytest.mark.parametrize("table", sorted(TABLES))
def test_the_bot_has_exactly_these_privileges_on_each_table(db, table):
    granted = {
        p
        for p in EVERY_PRIVILEGE
        if scalar(db, "SELECT has_table_privilege(%s, %s, %s)", (ROLE, f"public.{table}", p))
    }
    assert granted == TABLES[table]


def test_the_only_column_level_update_is_the_returning_user_touch(db):
    rows = db.execute(
        "SELECT table_name, column_name FROM information_schema.column_privileges "
        "WHERE grantee = %s AND privilege_type = 'UPDATE' AND table_schema = 'public'",
        (ROLE,),
    ).fetchall()
    table_wide = {t for t, privileges in TABLES.items() if "UPDATE" in privileges}
    assert {(t, c) for t, c in rows if t not in table_wide} == COLUMN_UPDATES


def test_sequences_are_usable_only_for_rows_the_bot_adds(db):
    names = {r[0] for r in db.execute("SELECT sequencename FROM pg_sequences WHERE schemaname = 'public'")}
    usable = {
        n
        for n in names
        if scalar(db, "SELECT has_sequence_privilege(%s, %s, 'USAGE')", (ROLE, f"public.{n}"))
    }
    assert usable == SEQUENCES <= names


PURGE = "public.purge_resolved_pii(interval, interval)"


def test_the_bot_cannot_run_the_purge(db):
    assert scalar(db, "SELECT to_regprocedure(%s) IS NOT NULL", (PURGE,))  # it exists, so this isn't vacuous
    may_run = scalar(db, "SELECT has_function_privilege(%s, %s, 'EXECUTE')", (ROLE, PURGE))
    assert not may_run


def test_the_bot_may_run_exactly_the_denied_report_delete_and_nothing_else(db):
    functions = {
        r[0]
        for r in db.execute(
            "SELECT p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = 'public' AND has_function_privilege(%s, p.oid, 'EXECUTE') "
            "AND p.prokind = 'f' AND p.prorettype <> 'trigger'::regtype",  # trigger functions can't be called
            (ROLE,),
        )
    }
    assert functions == FUNCTIONS_THE_BOT_MAY_RUN


# --- what it is, and what it can never do -----------------------------------------------------------------


def test_the_role_is_a_plain_group_nobody_can_log_in_as(db):
    row = db.execute(
        "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls, rolcanlogin "
        "FROM pg_roles WHERE rolname = %s",
        (ROLE,),
    ).fetchone()
    assert row == (False, False, False, False, False, False)


def test_it_is_not_tied_to_the_dashboard_role(db):
    assert not scalar(db, "SELECT pg_has_role(%s, 'dashboard_ro', 'member')", (ROLE,))
    assert not scalar(db, "SELECT pg_has_role('dashboard_ro', %s, 'member')", (ROLE,))


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE sneaky (a int)",
        "CREATE SCHEMA sneaky",
        "DROP TABLE reports",
        "ALTER TABLE reports ADD COLUMN sneaky int",
        "TRUNCATE reports",
        "DELETE FROM reports",
        "UPDATE reports SET title = 'x'",
        "UPDATE reporters SET created_at = now()",
        "SELECT * FROM schema_migrations",
        "SELECT * FROM dashboard_reports",
        "SELECT purge_resolved_pii()",
        "CREATE ROLE sneaky",
        "ALTER ROLE bot_rw SUPERUSER",
        "CREATE FUNCTION sneaky() RETURNS int AS 'select 1' LANGUAGE sql",
    ],
)
def test_the_bot_is_refused(db, statement):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_bot(db, statement)


# --- and what it does need still works -----------------------------------------------------------------


def test_everything_the_bot_does_for_a_report_is_allowed(db):
    reporter = as_bot(
        db,
        "INSERT INTO reporters (discord_uid) VALUES (1) ON CONFLICT (discord_uid) "
        "DO UPDATE SET discord_uid = EXCLUDED.discord_uid RETURNING id",
    )[0][0]
    report = as_bot(
        db,
        "INSERT INTO reports (kind, title, description, bug_type_id, reporter_id) "
        "VALUES ('bug', 't', 'd', 1, %s) RETURNING id",
        (reporter,),
    )[0][0]
    as_bot(
        db,
        "INSERT INTO attachments (report_id, filename, content_type, size_bytes, "
        "discord_channel_id, discord_message_id) VALUES (%s, 'a.png', 'image/png', 5, 1, 2)",
        (report,),
    )
    as_bot(db, "INSERT INTO report_cards (report_id, channel_id, message_id) VALUES (%s, 1, 2)", (report,))
    assert as_bot(db, "SELECT count(*) FROM reports WHERE id = %s", (report,)) == [(1,)]
    assert as_bot(db, "SELECT count(*) FROM systems")[0][0] > 0


def test_the_helper_leaves_nothing_behind(db, migrated_url):
    as_bot(db, "INSERT INTO reporters (discord_uid) VALUES (987654321)")
    db.rollback()
    with psycopg.connect(migrated_url) as other:
        assert other.execute("SELECT count(*) FROM reporters WHERE discord_uid = 987654321").fetchone() == (
            0,
        )


async def test_the_bot_tests_really_run_as_the_bots_role(aconn):
    """Otherwise a missing grant would only show up on the server."""
    assert (await (await aconn.execute("SELECT current_user")).fetchone())[0] == ROLE


def test_a_role_that_already_exists_with_the_wrong_powers_is_corrected(admin_url, make_database):
    """Roles belong to the whole server, not one database, so one might already be there, set up wrongly."""
    with psycopg.connect(admin_url, autocommit=True) as conn:
        try:
            conn.execute(f"ALTER ROLE {ROLE} LOGIN CREATEDB CREATEROLE")
            from feedback_pipeline.migrate import migrate

            migrate(make_database())
            row = conn.execute(
                "SELECT rolcanlogin, rolcreatedb, rolcreaterole, rolsuper FROM pg_roles WHERE rolname = %s",
                (ROLE,),
            ).fetchone()
            assert row == (False, False, False, False)
        finally:
            conn.execute(f"ALTER ROLE {ROLE} NOLOGIN NOCREATEDB NOCREATEROLE")
