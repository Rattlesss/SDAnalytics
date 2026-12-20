"""Tests for the migration runner, using small fake migration folders."""

from __future__ import annotations

import psycopg
import pytest

from feedback_pipeline.migrate import MIGRATIONS_DIR, MigrationError, migrate, status


def write(dir_, name, sql):
    (dir_ / name).write_text(sql)


def tables(url):
    with psycopg.connect(url) as conn:
        rows = conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"
        ).fetchall()
    return [r[0] for r in rows]


def test_applies_in_order_and_records_them(make_database, tmp_path):
    url = make_database()
    write(tmp_path, "002_b.sql", "CREATE TABLE b (a_id INT REFERENCES a(id));")
    write(tmp_path, "001_a.sql", "CREATE TABLE a (id INT PRIMARY KEY);")

    assert migrate(url, tmp_path) == ["001_a.sql", "002_b.sql"]
    assert tables(url) == ["a", "b", "schema_migrations"]
    assert status(url, tmp_path) == [("001_a.sql", True), ("002_b.sql", True)]


def test_second_run_applies_nothing(make_database, tmp_path):
    url = make_database()
    write(tmp_path, "001_a.sql", "CREATE TABLE a (id INT);")

    migrate(url, tmp_path)
    assert migrate(url, tmp_path) == []


def test_only_new_files_are_applied(make_database, tmp_path):
    url = make_database()
    write(tmp_path, "001_a.sql", "CREATE TABLE a (id INT);")
    migrate(url, tmp_path)

    write(tmp_path, "002_b.sql", "CREATE TABLE b (id INT);")
    assert status(url, tmp_path) == [("001_a.sql", True), ("002_b.sql", False)]
    assert migrate(url, tmp_path) == ["002_b.sql"]


def test_failed_migration_is_rolled_back_entirely(make_database, tmp_path):
    url = make_database()
    write(tmp_path, "001_ok.sql", "CREATE TABLE ok (id INT);")
    write(tmp_path, "002_bad.sql", "CREATE TABLE half (id INT);\nSELECT * FROM does_not_exist;")

    with pytest.raises(MigrationError, match=r"002_bad\.sql"):
        migrate(url, tmp_path)

    # 001 stays applied; nothing from 002 survives, and it is still pending.
    assert tables(url) == ["ok", "schema_migrations"]
    assert status(url, tmp_path) == [("001_ok.sql", True), ("002_bad.sql", False)]


def test_refuses_when_applied_file_was_edited(make_database, tmp_path):
    url = make_database()
    write(tmp_path, "001_a.sql", "CREATE TABLE a (id INT);")
    migrate(url, tmp_path)

    write(tmp_path, "001_a.sql", "CREATE TABLE a (id BIGINT);")
    with pytest.raises(MigrationError, match="edited after it was applied"):
        migrate(url, tmp_path)


def test_refuses_when_applied_file_was_deleted(make_database, tmp_path):
    url = make_database()
    write(tmp_path, "001_a.sql", "CREATE TABLE a (id INT);")
    migrate(url, tmp_path)

    (tmp_path / "001_a.sql").unlink()
    with pytest.raises(MigrationError, match="missing from disk"):
        migrate(url, tmp_path)


def test_real_migrations_apply_cleanly(make_database):
    url = make_database()
    applied = migrate(url)
    assert applied == sorted(p.name for p in MIGRATIONS_DIR.glob("*.sql"))
    assert migrate(url) == []
