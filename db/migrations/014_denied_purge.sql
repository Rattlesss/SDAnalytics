-- 014: delete a denied report for good once its retention has passed.
--
-- Staff deny a report with a button (013). The bot deletes the Discord messages (card and screenshot) for
-- reports denied more than 72 hours ago, then calls this function to delete the rows. The function, not a
-- table-wide DELETE grant, is all the bot gets: it deletes only reports that are `invalid`, were closed
-- longer ago than `retention`, and are not the original of a duplicate. Screenshot and card records go with
-- the report (ON DELETE CASCADE), and a reporter left with no reports is deleted too.
--
-- The window (72 hours) lives in the bot (DENIED_RETENTION_HOURS) and is passed in, like the privacy text
-- that states it (PRIVACY.md), so the code and the notice are checked against each other by tests.

CREATE FUNCTION delete_denied_reports(ids INTEGER[], retention INTERVAL)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    DELETE FROM reports r
     WHERE r.id = ANY(ids)
       AND r.status = 'invalid'
       AND r.resolved_at < now() - retention
       AND NOT EXISTS (SELECT 1 FROM reports d WHERE d.duplicate_of = r.id);
    GET DIAGNOSTICS deleted_count = ROW_COUNT;

    DELETE FROM reporters p
     WHERE NOT EXISTS (SELECT 1 FROM reports r WHERE r.reporter_id = p.id);

    RETURN deleted_count;
END;
$$;

REVOKE ALL ON FUNCTION delete_denied_reports(INTEGER[], INTERVAL) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION delete_denied_reports(INTEGER[], INTERVAL) TO bot_rw;
