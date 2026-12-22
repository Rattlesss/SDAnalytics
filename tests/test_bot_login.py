"""The bot's real login (`sdbot`): made by the migration runner from BOT_DB_PASSWORD, never from a file.

Passwords can't live in migrations (they're committed), so after the migrations run, the runner creates or
updates the login and puts it in `bot_rw`. Running it again is harmless, and changing the password in .env
and deploying again changes it in the database.
"""

from __future__ import annotations

import re
import secrets
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from feedback_pipeline import migrate as mg
from feedback_pipeline.bot import repository as repo

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = secrets.token_hex(16)  # made fresh for every run: no password-shaped text lives in the code
OTHER = secrets.token_hex(16)


@pytest.fixture
def login(admin_url, monkeypatch):
    """A throwaway login name, so tests never touch the real `sdbot` of whatever cluster they run on."""
    name = f"sdbot_test_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(mg, "BOT_LOGIN", name)
    yield name
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f'DROP ROLE IF EXISTS "{name}"')


def as_login(url, name, password):
    return make_conninfo(url, user=name, password=password)


def test_it_creates_a_login_that_can_connect(migrated_url, login):
    mg.ensure_bot_login(migrated_url, PASSWORD)
    with psycopg.connect(as_login(migrated_url, login, PASSWORD)) as conn:
        assert conn.execute("SELECT current_user").fetchone() == (login,)


def test_the_login_is_ordinary_and_in_the_bot_group(migrated_url, login):
    mg.ensure_bot_login(migrated_url, PASSWORD)
    with psycopg.connect(migrated_url) as conn:
        row = conn.execute(
            "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls, rolconnlimit "
            "FROM pg_roles WHERE rolname = %s",
            (login,),
        ).fetchone()
        assert row == (False, False, False, False, False, 10)
        assert conn.execute("SELECT pg_has_role(%s, 'bot_rw', 'member')", (login,)).fetchone()[0]


def test_the_wrong_password_is_refused(migrated_url, login):
    mg.ensure_bot_login(migrated_url, PASSWORD)
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(as_login(migrated_url, login, OTHER))


def test_running_it_again_changes_nothing_and_a_new_password_replaces_the_old(migrated_url, login):
    mg.ensure_bot_login(migrated_url, PASSWORD)
    mg.ensure_bot_login(migrated_url, PASSWORD)
    psycopg.connect(as_login(migrated_url, login, PASSWORD)).close()
    mg.ensure_bot_login(migrated_url, OTHER)
    psycopg.connect(as_login(migrated_url, login, OTHER)).close()
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(as_login(migrated_url, login, PASSWORD))


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "short",
        "has a space 12345678901234",
        "quote'12345678901234567890",
        "x" * 129,
        "pässword" * 4,
        "semi;colon" * 4,
    ],
)
def test_a_password_that_is_not_plain_and_long_is_refused_without_echoing_it(migrated_url, login, bad):
    with pytest.raises(mg.MigrationError) as problem:
        mg.ensure_bot_login(migrated_url, bad)
    assert "BOT_DB_PASSWORD" in str(problem.value)
    if bad:
        assert bad not in str(problem.value)
    with psycopg.connect(migrated_url) as conn:  # and nothing was created
        assert conn.execute("SELECT count(*) FROM pg_roles WHERE rolname = %s", (login,)).fetchone() == (0,)


def test_the_real_login_cannot_do_what_the_bot_must_never_do(migrated_url, login):
    mg.ensure_bot_login(migrated_url, PASSWORD)
    with psycopg.connect(as_login(migrated_url, login, PASSWORD)) as conn:
        for statement in (
            "CREATE TABLE sneaky (a int)",
            "DELETE FROM reports",
            "SELECT * FROM schema_migrations",
            "SELECT purge_resolved_pii()",
            "SET ROLE postgres",
            "CREATE ROLE sneaky",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                conn.execute(statement)


async def test_the_bot_works_end_to_end_through_the_real_login(migrated_url, login):
    mg.ensure_bot_login(migrated_url, PASSWORD)
    async with await psycopg.AsyncConnection.connect(as_login(migrated_url, login, PASSWORD)) as conn:
        await conn.execute("SELECT 1")
        ref = await repo.load_reference_data(conn)
        assert ref.bug_types and ref.systems
        report_id = await repo.create_report(
            conn, 4242, repo.NewReport(title="t", description="d", bug_type_id=1)
        )
        await repo.add_attachment(conn, report_id, 1, 2, "a.png", "image/png", 5)
        await repo.set_report_channel(conn, 50)
        await repo.add_report_card(conn, report_id, 50, 60)
        await repo.set_changelog_channel(conn, 51, "0.6.11")
        await repo.record_changelog_post(conn, 51, "0.6.11", 61)
        assert await repo.get_report_channel(conn) == 50
        assert await repo.posted_versions(conn, 51) == {"0.6.11"}
        assert [m.report_id for m in await repo.reports_missing_card(conn, 99)] == [report_id]
        await conn.rollback()  # leave nothing behind in the shared test database


def test_main_makes_the_login_when_the_password_is_set(migrated_url, login, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    monkeypatch.setenv("BOT_DB_PASSWORD", PASSWORD)
    assert mg.main([]) == 0
    psycopg.connect(as_login(migrated_url, login, PASSWORD)).close()
    assert PASSWORD not in capsys.readouterr().out


def test_main_without_a_password_skips_the_login_and_says_so(migrated_url, login, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    monkeypatch.delenv("BOT_DB_PASSWORD", raising=False)
    assert mg.main([]) == 0
    assert "BOT_DB_PASSWORD" in capsys.readouterr().out
    with psycopg.connect(migrated_url) as conn:
        assert conn.execute("SELECT count(*) FROM pg_roles WHERE rolname = %s", (login,)).fetchone() == (0,)


def test_main_reports_a_bad_password_as_an_error(migrated_url, login, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    monkeypatch.setenv("BOT_DB_PASSWORD", "nope")
    assert mg.main([]) == 1
    assert "BOT_DB_PASSWORD" in capsys.readouterr().err


# --- the production stack uses it ----------------------------------------------------------------------


def service(compose: str, name: str) -> str:
    """One service of docker-compose.prod.yml: from its two-space-indented name to the next one."""
    blocks = re.split(r"(?m)^(?=  [a-z][\w-]*:\s*$)", compose)
    return next(block for block in blocks if block.startswith(f"  {name}:"))


def test_the_bot_container_connects_as_the_bot_login_and_never_sees_the_superuser_password():
    compose = (ROOT / "docker-compose.prod.yml").read_text()
    bot = service(compose, "bot")
    assert f"postgresql://{mg.BOT_LOGIN}:${{BOT_DB_PASSWORD:?" in bot
    assert "POSTGRES_PASSWORD" not in bot and "POSTGRES_USER" not in bot


def test_the_migration_container_keeps_the_superuser_and_gets_the_bots_password():
    migrate = service((ROOT / "docker-compose.prod.yml").read_text(), "migrate")
    assert "${POSTGRES_USER}:${POSTGRES_PASSWORD}@db" in migrate
    assert "BOT_DB_PASSWORD: ${BOT_DB_PASSWORD:?" in migrate


def test_the_setting_is_documented_where_people_look():
    assert "BOT_DB_PASSWORD" in (ROOT / ".env.example").read_text()
    deploy = (ROOT / "DEPLOY.md").read_text()
    assert "BOT_DB_PASSWORD" in deploy and "openssl rand -hex 24" in deploy


def test_the_service_helper_finds_the_right_block():
    text = "services:\n  db:\n    a: 1\n  bot:\n    b: 2\n    # note\n    c: 3\n  other:\n    d: 4\n"
    assert service(text, "bot") == "  bot:\n    b: 2\n    # note\n    c: 3\n"
    assert "d: 4" in service(text, "other") and "b: 2" not in service(text, "other")
