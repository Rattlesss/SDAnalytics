-- 009: what the bot itself may do in the database, and nothing more.
--
-- The bot used to connect as the database's superuser, so one bug (or one leaked password) could
-- read, change or delete anything, including the purge guarantees. Now it connects as a login that
-- belongs to `bot_rw`, and `bot_rw` has only what the bot's code really uses (tests/test_bot_role.py
-- lists every table and fails if one is added without a decision).
--
-- `bot_rw` cannot log in. The login (`sdbot`) is made by the migration runner from BOT_DB_PASSWORD
-- in .env, because a password must never live in a file that is committed. See DEPLOY.md.
--
-- Not granted, on purpose: schema_migrations, the views (bugs, suggestions, dashboard_reports),
-- DELETE/TRUNCATE anywhere, the purge function (run by the server's own timer), and any DDL.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'bot_rw') THEN
        CREATE ROLE bot_rw NOLOGIN;
    END IF;
END
$$;
-- Roles belong to the whole server, not one database, so one may already exist (made by hand, or by an
-- earlier database). Say what it is every time rather than trust whatever it was.
ALTER ROLE bot_rw NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;

-- Dropdown contents: read only.
GRANT SELECT ON bug_types, platforms, systems, locations, versions TO bot_rw;

-- A report and who sent it: the bot adds these. It never edits or removes them (the daily purge does).
GRANT SELECT, INSERT ON reporters, reports, attachments TO bot_rw;
-- "Insert or touch" for a returning user changes only this column.
GRANT UPDATE (discord_uid) ON reporters TO bot_rw;

-- Where cards and release notes were posted: set up and moved by the bot.
GRANT SELECT, INSERT, UPDATE ON report_cards, report_channel, changelog_channel, changelog_posts TO bot_rw;

-- The counters for the rows it adds.
GRANT USAGE ON SEQUENCE reporters_id_seq, reports_id_seq, attachments_id_seq TO bot_rw;
