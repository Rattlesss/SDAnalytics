-- 010: let the bot delete a reporter, for `/forget-me`.
--
-- Deleting a `reporters` row is the whole job: `reports.reporter_id` is ON DELETE SET NULL (see 002),
-- so every report of that person stays, anonymous. This is the only DELETE the bot has, and it is on
-- the one table that holds personal data. `reports` still cannot be changed or removed by the bot.
GRANT DELETE ON reporters TO bot_rw;
