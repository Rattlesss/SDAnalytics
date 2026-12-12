# Goal
- Replace existing bug reporting and suggestion threads with a dedicated, scalable, and maintainable database & dashboard.


### Infrastructure
- Database: Postgres (free tier, e.g. Supabase)
- Intake: Discord bot (slash commands)
- Dashboard: Streamlit (planned; Supabase table editor in the meantime)


### PID Collection
- Discord UIDs only, stored in a single `reporters` table.
- Attachments: at most one image per report, kept in a private Discord staff channel (the DB stores only a reference). PNG, JPEG, WebP, AVIF, HEIC, GIF (first frame) and BMP are accepted; each is re-saved as PNG or JPEG, which strips hidden metadata.


### Information Handling / Compliance
- A reporter's Discord UID is removed 7 days after their report is closed. The report itself is kept, anonymously.
- Nightly backups are deleted after 14 days, so a removed UID is gone from every backup within 14 days.
- Hard cap: UIDs are removed once a reporter has had no new report for 180 days, whatever the report status.
- Users can have their data removed at any time.
- Both run through `purge_resolved_pii()` in `db/migrations/002_reports.sql`.


### Local setup
```bash
cp .env.example .env
docker compose up -d
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
```
Postgres listens on `localhost:5433`.

Apply migrations / check what's applied:
```bash
PYTHONPATH=src .venv/bin/python -m feedback_pipeline.migrate
PYTHONPATH=src .venv/bin/python -m feedback_pipeline.migrate --status
```
Never edit a migration that has been applied; add a new numbered file in `db/migrations/` instead.
The runner refuses to continue if an applied file changes.

Run the Discord bot (fill in the `DISCORD_*` values in `.env` first):
```bash
PYTHONPATH=src .venv/bin/python -m feedback_pipeline.bot
```
The bot needs the `bot` and `applications.commands` scopes, and permission to send
messages and attach files in the staff channel. It posts no reporter identity there.

Run tests (uses throwaway databases, never touches `feedback`):
```bash
.venv/bin/pytest
```


### Production
See [DEPLOY.md](DEPLOY.md): one Oracle Always Free VM running Postgres + the bot in Docker,
with a daily purge and nightly backups that expire after 14 days.


### Shutting down
To stop holding any personal data, run `DELETE FROM reporters;`. All reports stay, fully anonymous.


##### DEV NOTE
- Work in progress, maintained in spare time. Expect gaps; things get fixed as time allows.
