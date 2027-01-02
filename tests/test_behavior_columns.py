"""Migration 008: the two columns that held "expected" and "actual" are spelled the American way.

The old names are built from pieces here on purpose: tests/test_spelling.py would (rightly) flag them.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import psycopg
import pytest

from feedback_pipeline.migrate import MIGRATIONS_DIR, migrate

OLD = {"expected": "expected_behavio" + "ur", "actual": "actual_behavio" + "ur"}
NEW = {"expected": "expected_behavior", "actual": "actual_behavior"}
RENAME = "008_rename_behavior_columns.sql"


def columns_of(db, relation):
    rows = db.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s",
        (relation,),
    ).fetchall()
    return {row[0] for row in rows}


@pytest.mark.parametrize("relation", ["reports", "bugs", "dashboard_reports"])
def test_the_table_and_both_views_use_the_new_names(db, relation):
    found = columns_of(db, relation)
    assert set(NEW.values()) <= found
    assert not set(OLD.values()) & found


def test_nothing_in_the_database_is_still_named_the_old_way(db):
    word = "behavio" + "ur"
    swept = {
        "columns": "SELECT table_name || '.' || column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND column_name ILIKE %(p)s",
        "constraints": "SELECT conname FROM pg_constraint WHERE connamespace = 'public'::regnamespace "
        "AND conname ILIKE %(p)s",
        "indexes": "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' AND indexname ILIKE %(p)s",
    }
    for what, sql in swept.items():
        assert db.execute(sql, {"p": f"%{word}%"}).fetchall() == [], what


@pytest.mark.parametrize("field", list(NEW.values()))
def test_the_length_rules_survive_the_rename(db, field):
    db.execute("SELECT 1")  # open the outer transaction first, so the savepoints below roll back with it

    def insert(value):
        with db.transaction():
            db.execute(
                f"INSERT INTO reports (kind, title, description, bug_type_id, system_id, {field}) "
                "VALUES ('bug', 't', 'd', 1, 3, %s)",
                (value,),
            )

    insert("x" * 1000)  # the longest allowed
    for bad in ("", "x" * 1001):
        with pytest.raises(psycopg.errors.CheckViolation):
            insert(bad)


def test_the_new_names_stay_bug_only_fields(db):
    db.execute("SELECT 1")  # see the note in the length-rules test
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
        db.execute(
            "INSERT INTO reports (kind, title, description, system_id, expected_behavior) "
            "VALUES ('suggestion', 't', 'd', 3, 'only bugs have this')"
        )


@pytest.fixture
def live_database(make_database, tmp_path):
    """A database at migration 007 holding a real-looking bug, ready to be upgraded."""
    history = tmp_path / "history"
    history.mkdir()
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if path.name < RENAME:
            shutil.copy(path, history / path.name)
    url = make_database()
    assert migrate(url, history)[-1] == "007_changelog_posts.sql"
    with psycopg.connect(url) as conn:
        reporter = conn.execute("INSERT INTO reporters (discord_uid) VALUES (1) RETURNING id").fetchone()[0]
        conn.execute(
            f"INSERT INTO reports (kind, title, description, bug_type_id, system_id, reporter_id, "
            f"{OLD['expected']}, {OLD['actual']}) VALUES ('bug', 'Car explodes', 'It explodes', 1, 3, %s, "
            "'it drives', 'it explodes')",
            (reporter,),
        )
    return url


def test_upgrading_a_live_database_keeps_every_report(live_database):
    assert migrate(live_database)[:1] == [RENAME]  # the first one waiting; later migrations follow it
    with psycopg.connect(live_database) as conn:
        for relation in ("reports", "bugs"):
            row = conn.execute(f"SELECT expected_behavior, actual_behavior FROM {relation}").fetchone()
            assert row == ("it drives", "it explodes"), relation
        conn.execute("UPDATE reports SET status = 'triaged'")  # the dashboard only shows approved reports
        conn.execute("SET LOCAL ROLE dashboard_ro")
        row = conn.execute("SELECT expected_behavior, actual_behavior FROM dashboard_reports").fetchone()
        assert row == ("it drives", "it explodes")


def test_the_views_keep_their_protections_through_the_upgrade(live_database):
    def settings(conn):
        rows = conn.execute(
            "SELECT relname, reloptions FROM pg_class WHERE relname IN ('bugs', 'dashboard_reports')"
        ).fetchall()
        return {name: sorted(options) for name, options in rows}

    with psycopg.connect(live_database) as conn:
        before = settings(conn)
    migrate(live_database)
    with psycopg.connect(live_database) as conn:
        assert (
            settings(conn)
            == before
            == {
                "bugs": ["check_option=cascaded", "security_invoker=true"],
                "dashboard_reports": ["security_barrier=true"],
            }
        )
        can = lambda table: conn.execute(  # noqa: E731
            "SELECT has_table_privilege('dashboard_ro', %s, 'SELECT')", (table,)
        ).fetchone()[0]
        assert can("dashboard_reports") is True and can("reports") is False and can("bugs") is False


def test_the_upgrade_does_not_rewrite_history(live_database):
    """Applied migrations are checksummed: the runner would refuse a changed 004 or 006."""
    migrate(live_database)
    for old_file in ("004_bug_fields_and_views.sql", "006_dashboard_view.sql"):
        assert OLD["expected"] in (Path(MIGRATIONS_DIR) / old_file).read_text()
    assert migrate(live_database) == []  # nothing left to apply, and no checksum complaint
