# Goal
- Replace existing bug reporting and suggestion threads with a dedicated, scalable, and maintainable database & dashboard.


### Infrastructure
- Database: Postgres (free tier, e.g. Supabase)
- Intake: Discord bot. `/report` opens a private panel for a bug report or a suggestion
- Dashboard: Streamlit (planned; Supabase table editor in the meantime)


### PID Collection
- Discord UIDs only, stored in a single `reporters` table.
- Attachments: at most one image per report, kept in a private Discord report channel (the DB stores only a reference). PNG, JPEG, WebP, AVIF, HEIC, GIF (first frame) and BMP are accepted; each is re-saved as PNG or JPEG, which strips hidden metadata.


### Information Handling / Compliance
The player-facing version of this section is [PRIVACY.md](PRIVACY.md); tests keep the numbers in sync.

- A reporter's Discord UID is removed 7 days after their report is closed. The report itself is kept, anonymously.
- Nightly backups are deleted after 14 days, so a removed UID is gone from every backup within 14 days.
- Backups are encrypted before they leave the server; the private key is kept offline, never on the server.
- Hard cap: UIDs are removed once a reporter has had no new report for 180 days, whatever the report status.
- Users can have their data removed at any time.
- Both run through `purge_resolved_pii()` in `db/migrations/002_reports.sql`.


### Dashboard data
A dashboard reads the `dashboard_reports` view through the `dashboard_ro` role (migration `006`). The view has
plain names and no reporter or Discord message IDs, and the role can read that one view and nothing else, so a
dashboard can never show who sent a report. Any new column is a deliberate privacy decision:
`tests/test_dashboard_access.py` lists the allowed columns. When a dashboard exists, create its login on the
server with `CREATE ROLE dashboard LOGIN PASSWORD '...' IN ROLE dashboard_ro;`.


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
messages, embed links and attach files in the report channel. It posts no reporter identity there.

`/report` opens a panel only the reporter can see, wherever they run it. They pick Bug or
Suggestion, write the description in a form, choose details from dropdowns and can add one
screenshot. Nothing is saved until **Submit**. Then the report card goes to the private report
channel, not to where `/report` was run. A draft is kept in memory only, and is dropped after
15 minutes without a click (an open form counts as activity for up to an hour) or when the bot restarts.

Report cards only appear once a channel is chosen (needs **Manage Server**):
- `/set-report-channel` picks the channel, and can move it later.
- `/backfill` posts every report that has no card in that channel yet, oldest first, 50 at a time.
  Screenshots aren't copied: the card links to the original post if there was one.

Release notes (also **Manage Server**):
- `/set-changelog-channel` picks the channel. Each time a new version starts, the bot posts that
  version's `CHANGELOG.md` entry there once, so the post doubles as proof the update landed.
  Choosing a channel never posts old entries by itself.
- `/backfill-changelog` posts every entry the channel hasn't had, oldest first (30 at a time). Add
  `preview` to list them first. A new channel, or a bot moved to a new server, starts empty.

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
