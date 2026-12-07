-- 002: reports, reporters (PID), attachments, and the PID purge.
--
-- Design notes:
--   * Personal data (the Discord UID) lives ONLY in `reporters`. Reports point at a
--     reporter with a nullable FK, so purging PID = unlink + delete the reporter row.
--     The report itself stays for analytics, just anonymous.
--   * Bugs and suggestions share one `reports` table (`kind` column); bug-only
--     fields are nullable and enforced with a CHECK.
--   * Attachments are NOT stored in Postgres. We store a pointer to a Discord message
--     (in a private staff channel) that holds the image. Keeps the DB tiny.

-- ---------------------------------------------------------------------------
-- Cleanup from 001: fix the platform typos and move "unsupported" into a column.
-- ---------------------------------------------------------------------------
ALTER TABLE platforms ADD COLUMN supported BOOLEAN NOT NULL DEFAULT TRUE;

UPDATE platforms SET name = 'linux', supported = FALSE WHERE name = 'linux [unspported]';
UPDATE platforms SET name = 'macos', supported = FALSE WHERE name = 'MacOS [unspported]';
UPDATE platforms SET name = 'steamdeck' WHERE name = 'Steamdeck';
UPDATE platforms SET name = 'other'     WHERE name = 'Other';

-- ---------------------------------------------------------------------------
-- Enums
-- ---------------------------------------------------------------------------
CREATE TYPE report_kind AS ENUM ('bug', 'suggestion');

-- Order matters for sorting in the dashboard. The last four are "closed" states.
CREATE TYPE report_status AS ENUM (
    'new',          -- just submitted, nobody has looked yet
    'triaged',      -- looked at, categorised, accepted as valid
    'in_progress',  -- someone is working on it
    'resolved',     -- fixed / implemented
    'wont_fix',     -- valid but not doing it
    'duplicate',    -- see reports.duplicate_of
    'invalid'       -- not reproducible, spam, not a bug
);

-- ---------------------------------------------------------------------------
-- Reporters: the ONLY table holding personal data.
-- ---------------------------------------------------------------------------
CREATE TABLE reporters (
    id          SERIAL PRIMARY KEY,
    discord_uid BIGINT NOT NULL UNIQUE,   -- Discord snowflake; fits in BIGINT
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Reports
-- ---------------------------------------------------------------------------
CREATE TABLE reports (
    id            SERIAL PRIMARY KEY,
    kind          report_kind   NOT NULL,
    status        report_status NOT NULL DEFAULT 'new',

    title         TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 200),
    description   TEXT NOT NULL CHECK (length(description) BETWEEN 1 AND 4000),

    area_id       INTEGER REFERENCES areas(id),
    version_id    INTEGER REFERENCES versions(id),
    platform_id   INTEGER REFERENCES platforms(id),
    bug_type_id   INTEGER REFERENCES bug_types(id),

    -- NULL once PID has been purged (or the user asked to be forgotten).
    reporter_id   INTEGER REFERENCES reporters(id) ON DELETE SET NULL,

    duplicate_of  INTEGER REFERENCES reports(id),

    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at   TIMESTAMPTZ,            -- set automatically on entering a closed status
    pii_purged_at TIMESTAMPTZ,            -- when reporter_id was cleared by the purge

    -- Suggestions don't have a bug type.
    CONSTRAINT bug_type_only_on_bugs CHECK (kind = 'bug' OR bug_type_id IS NULL),
    -- A duplicate must say what it duplicates, and nothing else may.
    CONSTRAINT duplicate_has_target CHECK ((status = 'duplicate') = (duplicate_of IS NOT NULL)),
    CONSTRAINT not_duplicate_of_self CHECK (duplicate_of <> id)
);

CREATE INDEX reports_status_idx   ON reports (status);
CREATE INDEX reports_reporter_idx ON reports (reporter_id);
CREATE INDEX reports_created_idx  ON reports (created_at);

-- Keep updated_at / resolved_at correct no matter who changes the row
-- (bot, dashboard, or a manual SQL fix).
CREATE FUNCTION reports_set_timestamps() RETURNS trigger AS $$
BEGIN
    NEW.updated_at := now();

    IF NEW.status IN ('resolved', 'wont_fix', 'duplicate', 'invalid') THEN
        -- Entering a closed state: stamp it (keep the original stamp if already closed).
        IF TG_OP = 'INSERT' OR OLD.status NOT IN ('resolved', 'wont_fix', 'duplicate', 'invalid') THEN
            NEW.resolved_at := now();
        END IF;
    ELSE
        -- Reopened: clear it so the purge clock stops.
        NEW.resolved_at := NULL;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER reports_timestamps
    BEFORE INSERT OR UPDATE ON reports
    FOR EACH ROW EXECUTE FUNCTION reports_set_timestamps();

-- ---------------------------------------------------------------------------
-- Attachments: at most one image per report (enforced by UNIQUE(report_id)).
-- To allow more later, drop that constraint; nothing else changes.
--
-- The bot re-posts the user's image into a private staff channel and records that
-- message here. Discord CDN links expire, so the dashboard asks Discord for a fresh
-- URL using (channel_id, message_id) instead of storing a URL.
-- ---------------------------------------------------------------------------
CREATE TABLE attachments (
    id                 SERIAL PRIMARY KEY,
    report_id          INTEGER NOT NULL UNIQUE REFERENCES reports(id) ON DELETE CASCADE,
    discord_channel_id BIGINT  NOT NULL,
    discord_message_id BIGINT  NOT NULL,
    filename           TEXT    NOT NULL,
    content_type       TEXT    NOT NULL CHECK (content_type IN ('image/png', 'image/jpeg', 'image/webp')),
    size_bytes         INTEGER NOT NULL CHECK (size_bytes > 0 AND size_bytes <= 8 * 1024 * 1024),
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Set by the bot after it deletes the Discord message (screenshots can contain PID too).
    deleted_at         TIMESTAMPTZ
);

-- ---------------------------------------------------------------------------
-- PID purge. Run on a schedule (pg_cron or bot task). Safe to run repeatedly.
--   1. Unlink reporters from reports closed longer than `retention`.
--   2. Hard cap: unlink reporters whose most recent report is older than `max_age`,
--      even if reports are still open. If the project is abandoned (no new reports),
--      every UID is gone within `max_age`.
--   3. Delete reporters that no longer have any reports.
-- Returns how many reporters were deleted.
--
-- "Forget me" requests: just DELETE FROM reporters WHERE discord_uid = $1;
-- the FK's ON DELETE SET NULL unlinks every report in one go.
-- Shutting the project down: DELETE FROM reporters;  (reports stay, anonymous)
-- ---------------------------------------------------------------------------
CREATE FUNCTION purge_resolved_pii(
    retention INTERVAL DEFAULT INTERVAL '7 days',
    max_age   INTERVAL DEFAULT INTERVAL '180 days'
)
RETURNS INTEGER AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    -- 1. Closed reports past the retention window.
    UPDATE reports
       SET reporter_id = NULL,
           pii_purged_at = now()
     WHERE reporter_id IS NOT NULL
       AND resolved_at IS NOT NULL
       AND resolved_at < now() - retention;

    -- 2. Hard cap: reporters with no report newer than max_age.
    UPDATE reports
       SET reporter_id = NULL,
           pii_purged_at = now()
     WHERE reporter_id IN (
               SELECT reporter_id
                 FROM reports
                WHERE reporter_id IS NOT NULL
                GROUP BY reporter_id
               HAVING max(created_at) < now() - max_age
           );

    -- 3. Reporters left with no reports.
    DELETE FROM reporters r
     WHERE NOT EXISTS (SELECT 1 FROM reports p WHERE p.reporter_id = r.id);
    GET DIAGNOSTICS deleted_count = ROW_COUNT;

    RETURN deleted_count;
END;
$$ LANGUAGE plpgsql;
