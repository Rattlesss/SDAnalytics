-- 004: bug-only fields, and `bugs` / `suggestions` views.
--
-- Everything still lives in one `reports` table. The views give each side its own
-- "table" for the dashboard, the Supabase table editor and the bot.
-- If bugs grow many more fields of their own, move them to a 1:1 `bug_details` table.

-- ---------------------------------------------------------------------------
-- Bug-only fields (all optional; the bot decides what to ask for)
-- ---------------------------------------------------------------------------
ALTER TABLE reports
    ADD COLUMN steps_to_reproduce TEXT CHECK (length(steps_to_reproduce) BETWEEN 1 AND 2000),
    ADD COLUMN expected_behaviour TEXT CHECK (length(expected_behaviour) BETWEEN 1 AND 1000),
    ADD COLUMN actual_behaviour   TEXT CHECK (length(actual_behaviour)   BETWEEN 1 AND 1000),
    ADD CONSTRAINT bug_fields_only_on_bugs CHECK (
        kind = 'bug'
        OR (steps_to_reproduce IS NULL AND expected_behaviour IS NULL AND actual_behaviour IS NULL)
    );

-- ---------------------------------------------------------------------------
-- Views
--   security_invoker: the view uses the permissions of whoever queries it, not the
--     view owner, so it never bypasses access rules (matters on Supabase).
--   WITH CHECK OPTION: edits through a view must stay on that side, e.g. you can't
--     turn a row into a suggestion by editing it in `bugs`. Reclassify on `reports`.
-- These are simple views, so status changes etc. can be made directly through them.
-- ---------------------------------------------------------------------------
CREATE VIEW bugs WITH (security_invoker = true) AS
SELECT id, kind, status, title, description,
       steps_to_reproduce, expected_behaviour, actual_behaviour,
       bug_type_id, system_id, location_id, version_id, platform_id,
       reporter_id, duplicate_of,
       created_at, updated_at, resolved_at, pii_purged_at
  FROM reports
 WHERE kind = 'bug'
  WITH CHECK OPTION;

CREATE VIEW suggestions WITH (security_invoker = true) AS
SELECT id, kind, status, title, description,
       system_id, location_id, version_id,
       reporter_id, duplicate_of,
       created_at, updated_at, resolved_at, pii_purged_at
  FROM reports
 WHERE kind = 'suggestion'
  WITH CHECK OPTION;
