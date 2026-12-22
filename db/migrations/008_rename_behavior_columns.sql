-- 008: spell the two bug-report columns the American way, like the rest of the project.
--
--   expected_behaviour -> expected_behavior
--   actual_behaviour   -> actual_behavior
--
-- Why a new migration and not an edit of 004 / 006: the runner checksums every applied migration
-- and refuses a changed one, so history stays as it was and this renames on top of it.
--
-- RENAME COLUMN on the table keeps all data, and its CHECK rules follow the column. Two things
-- do not follow, so they are renamed here as well:
--   * the CHECK constraints' own names (generated from the old column names), and
--   * the output columns of the two views that expose these fields (a view keeps the name it was
--     created with). ALTER VIEW ... RENAME COLUMN renames in place, so each view keeps its options
--     (security_invoker / security_barrier / check option), its owner and its grants. Nothing is
--     dropped or recreated, so there is no moment when a view is missing.
--
-- The bot has to be restarted on the matching version: code that still reads the old names
-- fails until it is swapped (the updater takes a backup first and rolls back if the bot won't start).

ALTER TABLE reports RENAME COLUMN expected_behaviour TO expected_behavior;
ALTER TABLE reports RENAME COLUMN actual_behaviour TO actual_behavior;

ALTER TABLE reports RENAME CONSTRAINT reports_expected_behaviour_check TO reports_expected_behavior_check;
ALTER TABLE reports RENAME CONSTRAINT reports_actual_behaviour_check TO reports_actual_behavior_check;

ALTER VIEW bugs RENAME COLUMN expected_behaviour TO expected_behavior;
ALTER VIEW bugs RENAME COLUMN actual_behaviour TO actual_behavior;

ALTER VIEW dashboard_reports RENAME COLUMN expected_behaviour TO expected_behavior;
ALTER VIEW dashboard_reports RENAME COLUMN actual_behaviour TO actual_behavior;
