"""Tests for the real schema: constraints, timestamps, and the PID purge.

Every test runs inside a transaction that is rolled back afterwards.
Note: inside one transaction now() never changes, so "older than X" is
simulated by moving timestamps back with UPDATE.
"""

from __future__ import annotations

import psycopg
import pytest
from psycopg import errors


# --- helpers -----------------------------------------------------------------

def add_reporter(db, uid: int) -> int:
    return db.execute(
        "INSERT INTO reporters (discord_uid) VALUES (%s) RETURNING id", (uid,)
    ).fetchone()[0]


def add_report(db, reporter_id=None, kind="suggestion", status="new", **extra) -> int:
    cols = {"kind": kind, "status": status, "title": "t", "description": "d",
            "reporter_id": reporter_id, **extra}
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    return db.execute(
        f"INSERT INTO reports ({names}) VALUES ({marks}) RETURNING id", list(cols.values())
    ).fetchone()[0]


def report(db, report_id) -> dict:
    cur = db.cursor(row_factory=psycopg.rows.dict_row)
    return cur.execute("SELECT * FROM reports WHERE id = %s", (report_id,)).fetchone()


def reporter_uids(db) -> list[int]:
    return [r[0] for r in db.execute("SELECT discord_uid FROM reporters ORDER BY 1")]


def age(db, report_id, *, created=None, resolved=None):
    """Move a report's timestamps into the past, e.g. created='200 days'."""
    if created:
        db.execute("UPDATE reports SET created_at = now() - %s::interval WHERE id = %s",
                   (created, report_id))
    if resolved:
        db.execute("UPDATE reports SET resolved_at = now() - %s::interval WHERE id = %s",
                   (resolved, report_id))


def purge(db, *args) -> int:
    placeholders = ", ".join(["%s::interval"] * len(args))
    return db.execute(f"SELECT purge_resolved_pii({placeholders})", args).fetchone()[0]


# --- reference data ------------------------------------------------------------

def test_platform_names_cleaned_up(db):
    rows = db.execute("SELECT name, supported FROM platforms ORDER BY id").fetchall()
    assert rows == [("windows", True), ("linux", False), ("macos", False),
                    ("steamdeck", True), ("other", True)]


# --- constraints -----------------------------------------------------------------

def test_suggestions_cannot_have_a_bug_type(db):
    with pytest.raises(errors.CheckViolation, match="bug_type_only_on_bugs"):
        with db.transaction():
            add_report(db, kind="suggestion", bug_type_id=1)


def test_bugs_can_have_a_bug_type(db):
    rid = add_report(db, kind="bug", bug_type_id=1)
    assert report(db, rid)["bug_type_id"] == 1


def test_duplicate_status_requires_target(db):
    rid = add_report(db)
    with pytest.raises(errors.CheckViolation, match="duplicate_has_target"):
        with db.transaction():
            db.execute("UPDATE reports SET status = 'duplicate' WHERE id = %s", (rid,))


def test_duplicate_target_only_allowed_on_duplicates(db):
    original = add_report(db)
    with pytest.raises(errors.CheckViolation, match="duplicate_has_target"):
        with db.transaction():
            add_report(db, duplicate_of=original)


def test_marking_duplicate_with_target_works(db):
    original = add_report(db)
    dupe = add_report(db)
    db.execute("UPDATE reports SET status = 'duplicate', duplicate_of = %s WHERE id = %s",
               (original, dupe))
    assert report(db, dupe)["resolved_at"] is not None


def test_title_cannot_be_empty(db):
    with pytest.raises(errors.CheckViolation):
        with db.transaction():
            add_report(db, title="")


def test_discord_uid_is_unique(db):
    add_reporter(db, 123)
    with pytest.raises(errors.UniqueViolation):
        with db.transaction():
            add_reporter(db, 123)


def test_one_attachment_per_report(db):
    rid = add_report(db)
    sql = """INSERT INTO attachments
             (report_id, discord_channel_id, discord_message_id, filename, content_type, size_bytes)
             VALUES (%s, 1, %s, 'shot.png', 'image/png', 1000)"""
    db.execute(sql, (rid, 1))
    with pytest.raises(errors.UniqueViolation):
        with db.transaction():
            db.execute(sql, (rid, 2))


@pytest.mark.parametrize("content_type, size", [("image/gif", 1000), ("image/png", 9 * 1024 * 1024)])
def test_attachment_type_and_size_limits(db, content_type, size):
    rid = add_report(db)
    with pytest.raises(errors.CheckViolation):
        with db.transaction():
            db.execute(
                """INSERT INTO attachments
                   (report_id, discord_channel_id, discord_message_id, filename, content_type, size_bytes)
                   VALUES (%s, 1, 1, 'f', %s, %s)""",
                (rid, content_type, size),
            )


# --- timestamps -------------------------------------------------------------------

@pytest.mark.parametrize("closed", ["resolved", "wont_fix", "invalid"])
def test_closing_sets_resolved_at(db, closed):
    rid = add_report(db)
    assert report(db, rid)["resolved_at"] is None
    db.execute("UPDATE reports SET status = %s WHERE id = %s", (closed, rid))
    assert report(db, rid)["resolved_at"] is not None


def test_moving_between_closed_states_keeps_original_resolved_at(db):
    rid = add_report(db, status="resolved")
    age(db, rid, resolved="3 days")
    before = report(db, rid)["resolved_at"]
    db.execute("UPDATE reports SET status = 'wont_fix' WHERE id = %s", (rid,))
    assert report(db, rid)["resolved_at"] == before


def test_reopening_clears_resolved_at(db):
    rid = add_report(db, status="resolved")
    db.execute("UPDATE reports SET status = 'triaged' WHERE id = %s", (rid,))
    assert report(db, rid)["resolved_at"] is None


# --- PID purge -----------------------------------------------------------------------

def test_purge_removes_uid_7_days_after_close_but_keeps_report(db):
    r = add_reporter(db, 111)
    rid = add_report(db, r, status="resolved")
    age(db, rid, resolved="8 days")

    assert purge(db) == 1
    row = report(db, rid)
    assert row["reporter_id"] is None
    assert row["pii_purged_at"] is not None
    assert row["title"] == "t" and row["status"] == "resolved"   # report itself untouched
    assert reporter_uids(db) == []


def test_purge_keeps_uid_within_7_days(db):
    r = add_reporter(db, 111)
    rid = add_report(db, r, status="resolved")
    age(db, rid, resolved="6 days")

    assert purge(db) == 0
    assert report(db, rid)["reporter_id"] == r


def test_purge_keeps_uid_while_another_report_is_open(db):
    r = add_reporter(db, 111)
    closed = add_report(db, r, status="resolved")
    still_open = add_report(db, r)
    age(db, closed, resolved="8 days")

    assert purge(db) == 0
    assert report(db, closed)["reporter_id"] is None      # closed one unlinked
    assert report(db, still_open)["reporter_id"] == r     # open one keeps it
    assert reporter_uids(db) == [111]


def test_hard_cap_removes_uid_after_180_days_even_if_open(db):
    r = add_reporter(db, 111)
    rid = add_report(db, r)
    age(db, rid, created="181 days")

    assert purge(db) == 1
    assert report(db, rid)["reporter_id"] is None
    assert reporter_uids(db) == []


def test_hard_cap_spares_reporters_with_a_recent_report(db):
    r = add_reporter(db, 111)
    old = add_report(db, r)
    add_report(db, r)
    age(db, old, created="200 days")

    assert purge(db) == 0
    assert reporter_uids(db) == [111]


def test_purge_windows_are_configurable(db):
    r = add_reporter(db, 111)
    rid = add_report(db, r, status="resolved")
    age(db, rid, resolved="2 days")

    assert purge(db, "1 day", "180 days") == 1


def test_purge_is_safe_to_run_twice(db):
    r = add_reporter(db, 111)
    rid = add_report(db, r, status="resolved")
    age(db, rid, resolved="8 days")

    assert purge(db) == 1
    assert purge(db) == 0


def test_forget_me_unlinks_all_reports(db):
    r = add_reporter(db, 111)
    a = add_report(db, r)
    b = add_report(db, r, status="resolved")

    db.execute("DELETE FROM reporters WHERE discord_uid = 111")
    assert report(db, a)["reporter_id"] is None
    assert report(db, b)["reporter_id"] is None


def test_shutdown_deletes_all_pid_and_keeps_reports(db):
    for uid in (1, 2, 3):
        add_report(db, add_reporter(db, uid))

    db.execute("DELETE FROM reporters")
    assert reporter_uids(db) == []
    assert db.execute("SELECT count(*) FROM reports WHERE reporter_id IS NULL").fetchone()[0] == 3


# --- systems, locations, versions (003) ------------------------------------------------

def id_of(db, table, name_col, value) -> int:
    return db.execute(f"SELECT id FROM {table} WHERE {name_col} = %s", (value,)).fetchone()[0]


def test_seed_counts(db):
    counts = db.execute(
        "SELECT (SELECT count(*) FROM systems), (SELECT count(*) FROM locations), "
        "(SELECT count(*) FROM versions)"
    ).fetchone()
    assert counts == (14, 25, 3)


def test_only_stable_versions_are_supported(db):
    rows = db.execute("SELECT label FROM versions WHERE supported ORDER BY released_on").fetchall()
    assert [r[0] for r in rows] == ["0.8.0", "0.8.0b"]


def test_report_can_have_system_and_location(db):
    rid = add_report(
        db, kind="bug",
        system_id=id_of(db, "systems", "name", "vehicles"),
        location_id=id_of(db, "locations", "name", "Valley Airfield"),
        version_id=id_of(db, "versions", "label", "0.8.0b"),
    )
    row = report(db, rid)
    assert row["system_id"] is not None and row["location_id"] is not None


def test_system_and_location_are_optional(db):
    row = report(db, add_report(db))
    assert row["system_id"] is None and row["location_id"] is None


def test_unknown_location_is_rejected(db):
    with pytest.raises(errors.ForeignKeyViolation):
        with db.transaction():
            add_report(db, location_id=99999)


# --- bug fields and views (004) ---------------------------------------------------------

def test_bugs_can_have_repro_fields(db):
    rid = add_report(db, kind="bug", steps_to_reproduce="1. open map", expected_behaviour="loads",
                     actual_behaviour="crashes")
    assert report(db, rid)["steps_to_reproduce"] == "1. open map"


@pytest.mark.parametrize("field", ["steps_to_reproduce", "expected_behaviour", "actual_behaviour"])
def test_suggestions_cannot_have_repro_fields(db, field):
    with pytest.raises(errors.CheckViolation, match="bug_fields_only_on_bugs"):
        with db.transaction():
            add_report(db, kind="suggestion", **{field: "x"})


def test_views_split_by_kind(db):
    bug = add_report(db, kind="bug")
    suggestion = add_report(db, kind="suggestion")
    bug_ids = [r[0] for r in db.execute("SELECT id FROM bugs")]
    suggestion_ids = [r[0] for r in db.execute("SELECT id FROM suggestions")]
    assert bug in bug_ids and bug not in suggestion_ids
    assert suggestion in suggestion_ids and suggestion not in bug_ids


def test_status_can_be_changed_through_view(db):
    rid = add_report(db, kind="bug")
    db.execute("UPDATE bugs SET status = 'resolved' WHERE id = %s", (rid,))
    row = report(db, rid)
    assert row["status"] == "resolved" and row["resolved_at"] is not None   # trigger still runs


def test_view_cannot_move_row_to_other_side(db):
    rid = add_report(db, kind="bug")
    with pytest.raises(errors.WithCheckOptionViolation):
        with db.transaction():
            db.execute("UPDATE bugs SET kind = 'suggestion' WHERE id = %s", (rid,))


def test_reclassify_on_reports_table(db):
    rid = add_report(db, kind="suggestion")
    db.execute("UPDATE reports SET kind = 'bug' WHERE id = %s", (rid,))
    assert rid in [r[0] for r in db.execute("SELECT id FROM bugs")]
