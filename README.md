# SDAnalytics

A Discord bot and database that turn scattered bug reports and suggestions into structured, searchable
data, built for the SurrounDead community. Players press a button in a locked channel, fill in a short guided panel, and staff
get a clean card in a private channel. Reports become rows in Postgres instead of threads nobody can search.

Self-hosted on one small VM, updated by tagging a release, and designed so the data it keeps about
people is as small as possible. Maintained in spare time.

Source-available (read-only) · Python 3.14 · discord.py · Postgres 16 · Docker Compose · GitHub Actions · about 500 tests, 95%+ coverage


## What it does
- **The report buttons** (posted by `/post-report-panel` in a locked channel, and brought up to date in place with `/refresh-report-panel`) open a panel only the reporter can see: pick Bug or Suggestion, write the description in a
  form, choose details from dropdowns, add one screenshot. Nothing is saved until **Submit**.
- **Staff cards** go to a private report channel, never to the channel with the buttons, and carry
  no reporter identity.
- **Screenshots** in PNG, JPEG, WebP, AVIF, HEIC, GIF, or BMP are re-saved as clean PNG or JPEG, which strips
  hidden metadata.
- **Release notes:** when a new version starts, the bot posts that version's entry from `CHANGELOG-DISCORD.md` to a
  chosen channel. `/backfill-changelog` catches a new channel up.
- **Staff commands (Ban Members):** `/set-report-channel`, `/backfill`, `/set-changelog-channel`,
  `/backfill-changelog`.


## How it works
```
Discord  ->  bot (discord.py)  ->  Postgres 16  ->  read-only dashboard view (planned)
                                       |
              nightly encrypted backups, daily purge
```
- **Drafts live in memory only** and expire after 15 minutes of inactivity.
- **The database enforces the rules**, not just the code: the bot connects with its own limited role, and
  a dashboard would read one view that has no reporter column.
- **Releases deploy themselves.** A pull-based updater on the server deploys the newest `vX.Y.Z` tag that
  is on `main`, takes a backup first, waits for open drafts, and rolls back if the bot doesn't come up.
- Details: [DEPLOY.md](DEPLOY.md).


## Privacy by design
The player-facing version is [PRIVACY.md](PRIVACY.md); tests keep the numbers in both places in sync.
- The only personal data is a Discord user ID, in one table. Once it is removed, a report has no link to a person.
- That ID is removed 7 days after a report closes, and after 180 days without a new report whatever the
  status. A report that staff deny is deleted after 72 hours. Backups expire after 14 days, so a removed ID is
  gone from everywhere within about 3 weeks.
- Backups are encrypted before they leave the server.
- Built with GDPR and North American privacy law in mind. `/forget-me` deletes your Discord user ID and `/my-data` shows what is stored.


## Quality
- **Tests first.** A change starts as a failing test. About 500 tests run against a real Postgres.
- **`make check`** runs formatting (black, isort), lint (ruff), types (mypy), static analysis (bandit),
  dependency audit (pip-audit), secret scanning (gitleaks) and the tests with an 85% coverage minimum.
- **Mutation testing** (`make mutate`) deliberately breaks the code to find tests that don't notice.
- **Small, versioned PRs.** About 400 changed lines at most, files under 300 lines (a test enforces it),
  and every PR states its version or "none (internal)". Working rules: [AGENTS.md](AGENTS.md).


## About the maintainer and AI use
The maintainer works as an IT automation assistant, and this project is their own work to design, run and answer
for. AI (Claude Code) is used as an aid, not a replacement for the maintainer's own abilities: it speeds up
writing code and tests, while the maintainer decides what gets built, how, and whether it ships. **All code is
reviewed by the maintainer before it is pulled in.** Every change goes through a pull request with tests and the
checks above, and nothing is released or deployed without the maintainer's say-so. The design, the privacy
decisions and the responsibility for the result are the maintainer's.


## Run it locally
```bash
cp .env.example .env                     # then set POSTGRES_PASSWORD (and the matching DATABASE_URL)
docker compose up -d                      # Postgres on localhost:5433 (set POSTGRES_PASSWORD in .env first)
python3 -m venv .venv && .venv/bin/pip install --require-hashes -r requirements-dev.txt
PYTHONPATH=src .venv/bin/python -m feedback_pipeline.migrate
make check                                # the full suite; uses throwaway databases
```
Dependencies are locked with hashes. To change one, edit `requirements.in` (the bot) or `requirements-dev.in`
(the tools), then run `make lock` (it needs `pip-tools` in a throwaway venv; the Makefile says how) and commit both files.

To run the bot, fill in the `DISCORD_*` values in `.env` and start
`PYTHONPATH=src .venv/bin/python -m feedback_pipeline.bot`. Migrations are numbered files in
`db/migrations/`; an applied one is never edited, and the runner refuses to continue if one changes.


## Status
Work in progress, maintained in spare time. Version history: [CHANGELOG.md](CHANGELOG.md) (generated from `CHANGELOG-DISCORD.md`, the copy the bot posts; `make changelog` rebuilds it). Planned:
a staff dashboard.


## License
[PolyForm Strict 1.0.0](LICENSE) plus [additional terms](LICENSE-ADDENDUM.md): source-available to read and
evaluate. No redistribution, no modified copies, no running it for other people, no model training.
For any other use, ask.
