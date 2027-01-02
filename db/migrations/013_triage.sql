-- 013: staff triage. A report starts as `new`; Approve makes it `triaged`, Deny makes it `invalid`, and
-- Undo puts it back to `new` (the buttons are in bot/card_triage.py).
--
-- * The bot may change a report's status and nothing else about it. A column grant, not a table-wide
--   UPDATE, so a bug in the bot still can't edit a report's text or reporter.
-- * The dashboard only shows reports staff approved (and their later stages), so pending and denied
--   reports never reach the dev team. This is the same view as before with one added condition; the
--   database does the filtering, not the dashboard's code.

GRANT UPDATE (status) ON reports TO bot_rw;

CREATE OR REPLACE VIEW dashboard_reports WITH (security_barrier = true) AS
SELECT r.id,
       r.kind,
       r.status,
       r.title,
       r.description,
       r.steps_to_reproduce,
       r.expected_behavior,
       r.actual_behavior,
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
                WHERE a.report_id = r.id AND a.deleted_at IS NULL) AS has_screenshot,
       l.category AS location_group,
       r.used_mods
  FROM reports r
  LEFT JOIN bug_types bt ON bt.id = r.bug_type_id
  LEFT JOIN systems   s  ON s.id  = r.system_id
  LEFT JOIN locations l  ON l.id  = r.location_id
  LEFT JOIN platforms p  ON p.id  = r.platform_id
  LEFT JOIN versions  v  ON v.id  = r.version_id
 WHERE r.status NOT IN ('new', 'invalid');
