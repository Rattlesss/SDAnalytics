"""Guards for the privacy promises. These fail if a change quietly breaks one.

The promises: the Discord user ID lives only in `reporters`; nothing logs who someone is;
the retention numbers in the code, the bot's notice and PRIVACY.md all agree; secrets
stay out of git.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from feedback_pipeline.bot import report_draft as rd

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "feedback_pipeline"

# Attribute or variable names that identify a person.
PERSONAL_NAMES = {"user", "author", "member", "display_name", "global_name", "mention", "user_id", "uid"}
LOG_NAMES = {"log", "logger", "logging"}


# --- the user ID lives in one table ---------------------------------------------------


def test_discord_user_id_is_only_stored_in_reporters(db):
    rows = db.execute("""SELECT table_name, column_name FROM information_schema.columns
            WHERE table_schema = 'public'
              AND (column_name ILIKE '%uid%' OR column_name ILIKE '%user%' OR column_name ILIKE '%discord%')
            ORDER BY 1, 2""").fetchall()
    allowed = {("reporters", "discord_uid")}
    # Channel and message IDs identify places, not people (see migration 005).
    places = {c for _, c in rows if c.startswith("discord_channel") or c.startswith("discord_message")}
    assert {r for r in rows if r[1] not in places} == allowed


def test_reports_link_to_people_only_through_reporters(db):
    rows = db.execute("""SELECT tc.table_name, kcu.column_name
             FROM information_schema.table_constraints tc
             JOIN information_schema.key_column_usage kcu USING (constraint_name, table_schema)
             JOIN information_schema.constraint_column_usage ccu USING (constraint_name, table_schema)
            WHERE tc.constraint_type = 'FOREIGN KEY' AND ccu.table_name = 'reporters'""").fetchall()
    assert rows == [("reports", "reporter_id")]


# --- nothing logs who someone is ------------------------------------------------------


def people_in_log_calls(source: str) -> list[int]:
    """Line numbers of logging calls that mention a person (user, author, ID...)."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        owner = node.func.value
        if not (isinstance(owner, ast.Name) and owner.id in LOG_NAMES):
            continue
        for part in ast.walk(node):
            names = (
                {part.attr}
                if isinstance(part, ast.Attribute)
                else {part.id} if isinstance(part, ast.Name) else set()
            )
            if names & PERSONAL_NAMES:
                found.append(node.lineno)
                break
    return found


def test_the_log_scanner_catches_what_it_should():
    assert people_in_log_calls('log.info("saved by %s", interaction.user.id)') == [1]
    assert people_in_log_calls('log.warning("hi %s", user_id)') == [1]
    assert people_in_log_calls('logger.info(f"{interaction.user}")') == [1]
    assert people_in_log_calls('log.info("bug #%s saved", report_id)') == []
    assert people_in_log_calls('log.exception("failed", exc_info=error)') == []


def test_no_log_call_in_the_bot_mentions_a_person():
    offenders = {
        f"{path.relative_to(ROOT)}:{line}"
        for path in SRC.rglob("*.py")
        for line in people_in_log_calls(path.read_text())
    }
    assert offenders == set()


# --- retention numbers agree everywhere -----------------------------------------------


def test_database_purge_defaults_match_the_promise(db):
    args = db.execute("SELECT pg_get_function_arguments('purge_resolved_pii'::regproc)").fetchone()[0]
    assert "'7 days'" in args and "'180 days'" in args


def test_bot_notice_states_the_same_numbers(monkeypatch):
    monkeypatch.delenv("PRIVACY_CONTACT_EMAIL", raising=False)
    notice = rd.privacy_notice()
    for number in ("7 days", "180 days", "14 days"):
        assert number in notice


def test_privacy_page_states_the_same_numbers_and_contact():
    page = (ROOT / "PRIVACY.md").read_text()
    for number in ("7 days", "180 days", "14 days"):
        assert number in page
    assert "hello@rattles.dev" in page


def test_notice_and_page_both_point_to_the_self_service_commands(monkeypatch):
    monkeypatch.delenv("PRIVACY_CONTACT_EMAIL", raising=False)
    notice = rd.privacy_notice()
    page = (ROOT / "PRIVACY.md").read_text()
    for command in ("/forget-me", "/my-data"):
        assert command in notice
        assert f"`{command}`" in page
    assert "is planned" not in page and "A command to do this yourself" not in page


def test_deploy_guide_keeps_backups_for_the_promised_days():
    guide = (ROOT / "DEPLOY.md").read_text()
    assert "Number of days: **14**" in guide


# --- secrets stay out of git ----------------------------------------------------------


def test_env_file_is_gitignored():
    patterns = (ROOT / ".gitignore").read_text().splitlines()
    assert any(re.fullmatch(r"/?\.env", line.strip()) for line in patterns)


# --- the purposes are stated the same way everywhere ------------------------------------


def test_bot_notice_and_privacy_page_name_the_same_purposes(monkeypatch):
    monkeypatch.delenv("PRIVACY_CONTACT_EMAIL", raising=False)
    notice = rd.privacy_notice().lower()
    page = (ROOT / "PRIVACY.md").read_text().lower()
    for purpose in ("follow up", "misuse"):
        assert purpose in notice and purpose in page


def test_privacy_page_promises_ids_stay_off_cards_and_dashboard():
    page = " ".join((ROOT / "PRIVACY.md").read_text().split())  # ignore line wrapping
    assert "never show your Discord user ID" in page
    assert "can be seen only by the maintainer" in page


def test_agents_file_binds_any_dashboard_to_that_promise():
    agents = " ".join((ROOT / "AGENTS.md").read_text().split())
    assert "never shows a reporter's Discord user ID" in agents
