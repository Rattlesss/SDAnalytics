"""Test fixtures.

Tests need the local Postgres running (`docker compose up -d`). They never touch the
`feedback` database: each test session creates its own throwaway databases and drops
them afterwards.
"""

from __future__ import annotations

import uuid

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from changelog_world import bot, releases  # noqa: F401  # fixtures for the release-note tests
from deploy_world import world  # noqa: F401  # the fixture for the updater tests
from feedback_pipeline.migrate import MigrationError, database_url_from_env, migrate


@pytest.fixture(autouse=True)
def bot_state_dir(tmp_path, monkeypatch):
    """Keep the bot's hand-off files (draft count, draining flag) out of the real /tmp."""
    from feedback_pipeline.bot import maintenance

    monkeypatch.setattr(maintenance, "STATE_DIR", tmp_path)
    return tmp_path


@pytest.fixture(scope="session")
def admin_url() -> str:
    try:
        url = database_url_from_env()
        psycopg.connect(url, connect_timeout=3).close()
    except (MigrationError, psycopg.OperationalError) as e:
        pytest.exit(f"Can't reach Postgres. Is `docker compose up -d` running? ({e})", returncode=2)
    return url


@pytest.fixture(scope="session")
def make_database(admin_url):
    """Factory: create an empty throwaway database, return its URL. All dropped at session end."""
    created: list[str] = []

    def _make() -> str:
        name = f"test_{uuid.uuid4().hex[:12]}"
        with psycopg.connect(admin_url, autocommit=True) as conn:
            conn.execute(f'CREATE DATABASE "{name}"')
        created.append(name)
        return make_conninfo(admin_url, dbname=name)

    yield _make

    with psycopg.connect(admin_url, autocommit=True) as conn:
        for name in created:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="session")
def migrated_url(make_database) -> str:
    """One database with every real migration applied, shared by the schema tests."""
    url = make_database()
    migrate(url)
    return url


@pytest.fixture
def db(migrated_url):
    """A connection whose changes are rolled back after each test, so tests don't affect each other.

    To assert that a statement fails, wrap it in `with db.transaction():` (a savepoint)
    so the error doesn't abort the rest of the test.
    """
    conn = psycopg.connect(migrated_url)
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


@pytest.fixture
async def aconn(migrated_url):
    """An async connection whose changes are always rolled back.

    It runs as `bot_rw`, the bot's limited database role (see tests/test_bot_role.py).
    A transaction is opened up front on purpose: code under test that calls
    `conn.transaction()` then gets a savepoint inside it. Without this, that call
    would start (and commit) a real transaction and leak rows into later tests.
    """
    conn = await psycopg.AsyncConnection.connect(migrated_url)
    try:
        await conn.execute("SELECT 1")
        # Work as the bot's own role, exactly as in production: if the bot's code ever needs something
        # its grants don't give it, a test fails here instead of the bot failing on the server.
        await conn.execute("SET ROLE bot_rw")
        yield conn
    finally:
        await conn.rollback()
        await conn.close()
