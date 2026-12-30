-- 012: platforms have a set order on the form, and bug reports record whether the person has used mods.
--
-- * `platforms.position`: the order the form lists them (Windows, Steam Deck, Linux, macOS, Other).
-- * `reports.used_mods`: yes or no. Empty means unanswered (the form always asks bug reporters, and
--   the database leaves it nullable like the other form answers). Only bugs carry it.
-- * The dashboard view gains `used_mods` so reports can be filtered by it.

ALTER TABLE platforms ADD COLUMN position SMALLINT NOT NULL DEFAULT 50;
UPDATE platforms SET position = 1   WHERE name = 'Windows';
UPDATE platforms SET position = 2   WHERE name = 'Steam Deck';
UPDATE platforms SET position = 3   WHERE name = 'Linux';
UPDATE platforms SET position = 4   WHERE name = 'macOS';
UPDATE platforms SET position = 100 WHERE name = 'Other';

ALTER TABLE reports ADD COLUMN used_mods BOOLEAN;
ALTER TABLE reports ADD CONSTRAINT used_mods_only_on_bugs CHECK (kind = 'bug' OR used_mods IS NULL);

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
  LEFT JOIN versions  v  ON v.id  = r.version_id;
