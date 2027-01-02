# AGENTS.md

Guidance for anyone (human or AI) working on SDAnalytics. Keep this file short and current.

## What this is
A Discord bot plus Postgres that collects SurrounDead bug reports and suggestions.
Players use `/report` (a private panel); staff see report cards in a private channel.
Self-hosted on one small VM (see DEPLOY.md). Maintained in spare time.

## Privacy and security come first
This tool handles personal data (Discord user IDs) for a community that includes EU and North American
users. Follow GDPR and the relevant US/Canadian privacy laws as closely as practical.

- The Discord user ID lives **only** in the `reporters` table. Nothing else may store or log it.
- Never put a user ID, name or mention in logs, staff cards, errors or screenshots' filenames.
- The dashboard and the staff cards never show who sent a report. The one way to see it is the `Who sent this?`
  button (`bot/card_who.py`): it answers a moderator (Ban Members) privately, in an ephemeral message, and writes
  nothing to a channel or log. The maintainer also sees IDs, in the database (see PRIVACY.md).
- Collect the minimum. Nothing is saved before the user presses Submit; drafts stay in memory.
- Retention: ID removed 7 days after a report closes, hard cap 180 days, a denied report deleted 72 hours after
  it is denied, backups expire after 14 days.
  If you change a number, change the bot's privacy text, PRIVACY notice and DEPLOY.md together.
- Users must be able to have their data deleted at any time (`/forget-me` deletes the reporter row; `/my-data` shows what is stored).
- Screenshots: only real images (checked by decoding, never by file name), re-saved as PNG or JPEG so
  hidden metadata is gone. Never reuse the uploader's file name.
- Secrets live in `.env` only (gitignored). Never commit tokens. Use a **separate bot token and test
  server** for development; never run two bots on one token.
- Treat all user text as untrusted. No f-string SQL (use parameters). Don't render user text as pings.
- Don't add dependencies lightly; each one is attack surface. Edit `requirements.in` or `requirements-dev.in`,
  then `make lock`; the `.txt` files are hash-pinned locks and the image installs with `--require-hashes`.
  Base images in the `Dockerfile` and compose files are pinned by digest (Dependabot bumps them).

## How we work
- **Test first.** Write or extend the failing test, then the code. Fixes get a regression test.
- **Branch + PR for everything.** `main` only changes through a pull request. No direct pushes.
- **Every release is a version.** Each PR states its version (`MAJOR.MINOR.PATCH`, see CHANGELOG.md),
  and the tag (`vX.Y.Z`) is made when the PR merges. Small PRs, frequent patch versions (0.6.1, 0.6.2)
  are preferred over big releases.
- **Changelog on every PR.** Write the entry in `CHANGELOG-DISCORD.md` (the file the bot reads and posts), then
  run `make changelog` to regenerate `CHANGELOG.md`, the plain-markdown copy for GitHub; commit both. The
  changelog is for the maintainer and select staff, so write it technically: say what changed and where (commands, env vars, files, migration numbers in backticks),
  in present tense. Each entry in the Discord file is ready to paste into Discord: a `>>> # Feedback Bot vX.Y.Z` line, a
  `-# Month D, YYYY · Closed Beta` line (older entries say `pre-release`), then `## Added` / `Changed` / `Fixed` / `Removed` sections with one
  bullet per line and under 2,000 characters. Releases that only change hosting or configuration are described briefly
  ("configuration, no behavior change"). `tests/test_changelog.py` enforces the format and
  the forbidden words, and `tests/test_changelog_markdown.py` fails if `CHANGELOG.md` is out of date. Internal changes (version "none") get no entry and no tag.
- **American English.** Spell everything the American way (behavior, color, organize); `cancelled` is the
  one exception we keep. `tests/test_spelling.py` checks it.
- **A release tag deploys.** The server updates itself to the newest `vX.Y.Z` tag on main automatically
  (`deploy/update.sh`), so only tag after the PR is merged and CI is green.
- **Ask before** pushing, tagging, deploying, changing GitHub settings, or touching the server.
  Don't change the repo while only asked to read or plan.

## Keep things small and readable
- **Files:** aim for under 300 lines; 400 is the hard limit. Split by responsibility before it grows.
- **Functions:** short enough to read on one screen. Prefer plain code over clever code.
- **PRs:** one concern each, roughly 400 changed lines or fewer (tests included), so a human can
  review them properly. If it's bigger, split it into several versions.
- **No speculative code.** Build what's needed now; delete what's no longer used.
- Comments explain *why*, not what.

## Layout
- `src/feedback_pipeline/bot/` — the bot: `__main__.py` (commands), `report_panel.py` (the /report panel),
  `cards.py` (screenshot cleaning + staff cards), `staff.py` (card layout), `card_triage.py` (Approve / Deny /
  Undo), `card_who.py` (Who sent this?), `denied_purge.py` (deletes denied reports), `repository.py` and `repository_denied.py` (all SQL),
  `images.py`, `literal.py` (player text shown literally on cards), `validation.py`.
- `src/feedback_pipeline/migrate.py` and `db/migrations/` — numbered SQL migrations. Never edit one
  that has been applied; add a new file.
- `deploy/` and `docker-compose*.yml` — production. `tests/` — pytest (needs `docker compose up -d`).

## Dev stack and checks
Black + isort (formatting), ruff (lint and bandit-style security rules), mypy (types),
bandit and pip-audit (security), gitleaks (secrets), pytest with a coverage minimum (70% now, target 85%),
mutmut (mutation testing, before merges), pre-commit hooks, one `make check` command, and
GitHub Actions CI (checks only; deploys stay manual).

Everything is set up. Settings are in `pyproject.toml`; the Makefile, pre-commit hooks, CI workflow
(`.github/workflows/ci.yml`, one job named `check`), PR template and Dependabot config are in the repo.
The command to run before every push is:
```bash
docker compose up -d      # tests need Postgres
make check                # format check, lint, types, security scans, tests + coverage
make fmt                  # rewrite files into the project style
make mutate               # mutation testing (~30 s): run before merging a logic change (MODULE=changelog for one)
.venv/bin/pre-commit install   # once: fast checks on every commit
```
The coverage minimum in `pyproject.toml` started at the measured level and only goes up.
Never lower the coverage minimum or silence a rule to make a change pass; fix the cause.

`make mutate` lists the changes the tests did not notice. Each one needs a test that catches it, never an
exemption. Seven are known to change nothing, so ignore them: `"UTF-8"` for `"utf-8"`, `"png"`, `"jpeg"` and
`"WHITE"` for their capitals (Pillow ignores case), a different name for the `.tmp` scratch file in
`maintenance.py` (twice), and dropping `kind=BUG` in `to_report` (the default is already `"bug"`).

## Running it
See README.md (local setup, tests) and DEPLOY.md (production).
