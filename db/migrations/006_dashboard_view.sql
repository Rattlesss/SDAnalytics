-- 006: what a dashboard may read. Reports with plain names, and never who sent them.
--
-- Privacy promise (PRIVACY.md): the dev team and moderators see reports WITHOUT the reporter's
-- Discord user ID. That is enforced here, in the database, not left to the dashboard's code:
--   * `dashboard_reports` has no reporter column, no purge timestamp and no Discord message IDs.
--   * `dashboard_ro` can SELECT from that one view and nothing else: not the raw tables,
--     no writes, no functions, no creating objects.
--   * The view runs with its owner's rights (so the role needs no table access) and is a
--     security barrier (so a crafted filter can't peek at hidden rows or columns).
--
-- `dashboard_ro` cannot log in. When a dashboard exists, make a login that inherits it, on the server:
--   CREATE ROLE dashboard LOGIN PASSWORD '<long random value>' IN ROLE dashboard_ro;

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'dashboard_ro') THEN
        CREATE ROLE dashboard_ro NOLOGIN;
    END IF;
END
$$;

CREATE VIEW dashboard_reports WITH (security_barrier = true) AS
SELECT r.id,
       r.kind,
       r.status,
       r.title,
       r.description,
       r.steps_to_reproduce,
       r.expected_behaviour,
       r.actual_behaviour,
       bt.name  AS bug_type,
       s.name   AS system,
       l.name   AS location,
       p.name   AS platform,
       v.label  AS version,
       r.duplicate_of,
       r.created_at,
       r.updated_at,
       r.resolved_at,
       EXISTS (SELECT 1 FROM attachments a
                WHERE a.report_id = r.id AND a.deleted_at IS NULL) AS has_screenshot
  FROM reports r
  LEFT JOIN bug_types bt ON bt.id = r.bug_type_id
  LEFT JOIN systems   s  ON s.id  = r.system_id
  LEFT JOIN locations l  ON l.id  = r.location_id
  LEFT JOIN platforms p  ON p.id  = r.platform_id
  LEFT JOIN versions  v  ON v.id  = r.version_id;

REVOKE ALL ON dashboard_reports FROM PUBLIC;
GRANT SELECT ON dashboard_reports TO dashboard_ro;

-- Functions are executable by everyone unless told otherwise. The purge writes to the
-- database, so only its owner (the bot's login) may run it.
REVOKE EXECUTE ON FUNCTION purge_resolved_pii(INTERVAL, INTERVAL) FROM PUBLIC;
