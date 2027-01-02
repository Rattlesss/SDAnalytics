"""The data a future dashboard may read: reports with plain names, and never who sent them.

The promise (PRIVACY.md, AGENTS.md) is enforced here by the database itself: a read-only
role that can see ONE view and nothing else, so a bug in the dashboard can't leak user IDs.
"""

from __future__ import annotations

import psycopg
import pytest

ROLE = "dashboard_ro"
VIEW = "dashboard_reports"

# Adding a column here is a privacy decision: it must be something safe to show the dev team.
EXPECTED_COLUMNS = [
    "id",
    "kind",
    "status",
    "title",
    "description",
    "steps_to_reproduce",
    "expected_behavior",
    "actual_behavior",
    "bug_type",
    "system",
    "location",
    "platform",
    "version",
    "duplicate_of",
    "created_at",
    "updated_at",
    "resolved_at",
    "has_screenshot",
    "location_group",
    "used_mods",
]
RAW_TABLES = [
    "reporters",
    "reports",
    "attachments",
    "report_cards",
    "report_channel",
    "changelog_channel",
    "changelog_posts",
    "bugs",
    "suggestions",
]


def as_dashboard(db, sql, params=()):
    """Run one statement as the dashboard role (inside a savepoint, so a failure is contained)."""
    with db.transaction():
        db.execute(f"SET LOCAL ROLE {ROLE}")
        cursor = db.execute(sql, params)
        rows = cursor.fetchall() if cursor.description else []
        db.execute("RESET ROLE")  # SET LOCAL lasts to the end of the transaction, not the savepoint
        return rows


def add_report(db, uid=111, **extra) -> int:
    reporter_id = db.execute(
        "INSERT INTO reporters (discord_uid) VALUES (%s) ON CONFLICT (discord_uid) DO UPDATE "
        "SET discord_uid = EXCLUDED.discord_uid RETURNING id",
        (uid,),
    ).fetchone()[0]
    fields = {
        "kind": "bug",
        "title": "Car explodes",
        "description": "It explodes",
        "bug_type_id": 1,
        "system_id": 3,
        "reporter_id": reporter_id,
        "status": "triaged",  # the dashboard only shows reports staff approved
        **extra,
    }
    columns = ", ".join(fields)
    return db.execute(
        f"INSERT INTO reports ({columns}) VALUES ({', '.join(['%s'] * len(fields))}) RETURNING id",
        list(fields.values()),
    ).fetchone()[0]


# --- what it can see ----------------------------------------------------------------------


def test_view_has_exactly_the_approved_columns(db):
    columns = [
        r[0]
        for r in db.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = %s ORDER BY ordinal_position",
            (VIEW,),
        )
    ]
    assert columns == EXPECTED_COLUMNS


def test_view_shows_report_with_plain_names(db):
    report_id = add_report(db)
    (row,) = as_dashboard(
        db, f"SELECT bug_type, system, title, has_screenshot FROM {VIEW} WHERE id = %s", (report_id,)
    )
    assert row == ("Crash or freeze", "Vehicles", "Car explodes", False)


@pytest.mark.parametrize("status", ["new", "invalid"])
def test_reports_nobody_approved_never_reach_the_dashboard(db, status):
    report_id = add_report(db, status=status)
    assert as_dashboard(db, f"SELECT id FROM {VIEW} WHERE id = %s", (report_id,)) == []


@pytest.mark.parametrize("status", ["triaged", "in_progress", "resolved", "wont_fix"])
def test_approved_reports_and_their_later_stages_are_on_the_dashboard(db, status):
    report_id = add_report(db, status=status)
    assert as_dashboard(db, f"SELECT status::text FROM {VIEW} WHERE id = %s", (report_id,)) == [(status,)]


def test_a_report_leaves_the_dashboard_again_when_its_approval_is_undone(db):
    report_id = add_report(db)
    db.execute("UPDATE reports SET status = 'new' WHERE id = %s", (report_id,))
    assert as_dashboard(db, f"SELECT id FROM {VIEW} WHERE id = %s", (report_id,)) == []


def test_screenshot_flag_follows_the_attachment(db):
    report_id = add_report(db)
    db.execute(
        "INSERT INTO attachments "
        "(report_id, discord_channel_id, discord_message_id, filename, content_type, size_bytes) "
        "VALUES (%s, 1, 2, 'bug.png', 'image/png', 10)",
        (report_id,),
    )
    flag = "SELECT has_screenshot FROM " + VIEW + " WHERE id = %s"
    assert as_dashboard(db, flag, (report_id,)) == [(True,)]
    db.execute("UPDATE attachments SET deleted_at = now() WHERE report_id = %s", (report_id,))
    assert as_dashboard(db, flag, (report_id,)) == [(False,)]


def test_reports_stay_visible_after_the_reporter_is_purged(db):
    report_id = add_report(db, uid=222)
    db.execute("DELETE FROM reporters WHERE discord_uid = 222")
    assert as_dashboard(db, f"SELECT id FROM {VIEW} WHERE id = %s", (report_id,)) == [(report_id,)]


# --- what it must never see -------------------------------------------------------------------


@pytest.mark.parametrize("table", RAW_TABLES)
def test_role_cannot_read_the_raw_tables(db, table):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_dashboard(db, f"SELECT * FROM {table}")


def test_role_cannot_write_anything(db):
    report_id = add_report(db)
    # The view joins several tables, so Postgres may refuse the write for that reason before it
    # even checks permissions. Either way nothing is written; the real tables say "permission denied".
    blocked = (psycopg.errors.InsufficientPrivilege, psycopg.errors.ObjectNotInPrerequisiteState)
    for sql in (
        f"UPDATE {VIEW} SET status = 'resolved' WHERE id = {report_id}",
        f"DELETE FROM {VIEW} WHERE id = {report_id}",
        f"INSERT INTO {VIEW} (kind, title, description) VALUES ('bug', 't', 'd')",
    ):
        with pytest.raises(blocked):
            as_dashboard(db, sql)
    for sql in (
        "UPDATE reports SET status = 'resolved'",
        "DELETE FROM reports",
        "INSERT INTO reporters (discord_uid) VALUES (1)",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            as_dashboard(db, sql)
    assert db.execute("SELECT status FROM reports WHERE id = %s", (report_id,)).fetchone() == ("triaged",)


def test_role_cannot_run_the_purge_or_create_objects(db):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_dashboard(db, "SELECT purge_resolved_pii()")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_dashboard(db, "CREATE TABLE sneaky (x int)")


def test_role_is_not_a_login_or_a_superuser(db):
    row = db.execute(
        "SELECT rolcanlogin, rolsuper, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname = %s", (ROLE,)
    ).fetchone()
    assert row == (False, False, False, False)  # a login role is made separately, on the server


def test_view_is_a_security_barrier(db):
    """Stops a crafted filter from peeking at rows or columns the view hides."""
    options = db.execute("SELECT reloptions FROM pg_class WHERE relname = %s", (VIEW,)).fetchone()[0]
    assert "security_barrier=true" in options
