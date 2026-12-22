"""The commands in DEPLOY.md must work on a server whatever its database user is called."""

import re
from pathlib import Path

DEPLOY = (Path(__file__).resolve().parent.parent / "DEPLOY.md").read_text(encoding="utf-8")


def psql_commands():
    return [line for line in DEPLOY.splitlines() if "exec db" in line and "psql" in line]


def test_there_are_database_commands_to_check():
    assert len(psql_commands()) >= 3


def test_no_command_assumes_what_the_database_user_or_database_is_called():
    for line in psql_commands():
        assert not re.search(r"-U (feedback|postgres)\b", line), line
        assert not re.search(r"-d feedback\b", line), line
        assert '-U "$POSTGRES_USER"' in line and '-d "$POSTGRES_DB"' in line, line


def test_membership_is_checked_with_the_command_that_shows_it_on_postgres_16():
    assert "\\drg sdbot" in DEPLOY  # \du stopped listing memberships in Postgres 16
    assert "Member of" not in DEPLOY
