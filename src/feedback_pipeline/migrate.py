"""Apply the numbered SQL files in db/migrations/ to a Postgres database.

Usage (from the repo root, with the venv active):
    PYTHONPATH=src python -m feedback_pipeline.migrate            # apply pending migrations
    PYTHONPATH=src python -m feedback_pipeline.migrate --status   # show what's applied / pending

How it works:
  * Applied files are recorded in a `schema_migrations` table with a checksum.
  * Each file runs in its own transaction: if it fails, nothing from that file is kept.
  * If a file that was already applied has since been edited, the runner refuses to
    continue. Never edit an applied migration; add a new numbered file instead.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import psycopg
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = REPO_ROOT / "db" / "migrations"

# Any fixed number works; it just stops two runners migrating at the same time.
ADVISORY_LOCK_ID = 7_301_884

TRACKING_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    filename   TEXT PRIMARY KEY,
    checksum   TEXT NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


class MigrationError(Exception):
    pass


@dataclass(frozen=True)
class Migration:
    filename: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode()).hexdigest()


def load_migrations(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    """All *.sql files, sorted by name (so 001_ runs before 002_)."""
    files = sorted(directory.glob("*.sql"))
    return [Migration(f.name, f.read_text()) for f in files]


def applied_migrations(conn: psycopg.Connection) -> dict[str, str]:
    """{filename: checksum} for everything already applied."""
    rows = conn.execute("SELECT filename, checksum FROM schema_migrations").fetchall()
    return dict(rows)


def pending_migrations(conn: psycopg.Connection, migrations: list[Migration]) -> list[Migration]:
    """Migrations not yet applied. Raises if an applied file was changed or removed."""
    applied = applied_migrations(conn)
    on_disk = {m.filename for m in migrations}

    missing = sorted(set(applied) - on_disk)
    if missing:
        raise MigrationError(f"Applied migrations missing from disk: {', '.join(missing)}")

    for m in migrations:
        if m.filename in applied and applied[m.filename] != m.checksum:
            raise MigrationError(
                f"{m.filename} was edited after it was applied. "
                "Revert the edit and put the change in a new migration file."
            )

    return [m for m in migrations if m.filename not in applied]


def migrate(database_url: str, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply all pending migrations. Returns the filenames that were applied."""
    migrations = load_migrations(directory)
    applied_now: list[str] = []

    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(TRACKING_TABLE_SQL)
        conn.execute("SELECT pg_advisory_lock(%s)", (ADVISORY_LOCK_ID,))
        try:
            for m in pending_migrations(conn, migrations):
                try:
                    with conn.transaction():
                        # No parameters -> psycopg sends the whole file as one script.
                        conn.execute(m.sql)
                        conn.execute(
                            "INSERT INTO schema_migrations (filename, checksum) VALUES (%s, %s)",
                            (m.filename, m.checksum),
                        )
                except psycopg.Error as e:
                    raise MigrationError(f"{m.filename} failed and was rolled back: {e}") from e
                applied_now.append(m.filename)
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (ADVISORY_LOCK_ID,))

    return applied_now


def status(database_url: str, directory: Path = MIGRATIONS_DIR) -> list[tuple[str, bool]]:
    """[(filename, is_applied)] for every migration on disk."""
    migrations = load_migrations(directory)
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(TRACKING_TABLE_SQL)
        pending = {m.filename for m in pending_migrations(conn, migrations)}
    return [(m.filename, m.filename not in pending) for m in migrations]


def database_url_from_env() -> str:
    load_dotenv(REPO_ROOT / ".env")
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise MigrationError("DATABASE_URL is not set (copy .env.example to .env).")
    return url


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--status", action="store_true", help="show applied/pending and exit")
    args = parser.parse_args(argv)

    try:
        url = database_url_from_env()
        if args.status:
            for filename, is_applied in status(url):
                print(f"{'applied' if is_applied else 'PENDING'}  {filename}")
            return 0

        done = migrate(url)
        print("\n".join(f"applied  {f}" for f in done) if done else "Nothing to apply.")
        return 0
    except MigrationError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
