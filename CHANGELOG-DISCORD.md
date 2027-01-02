# Changelog

Versions are `MAJOR.MINOR.PATCH`, and each one has a git tag (`v0.5.0`).

- **1.0.0** is the full release. Until then every version is a pre-release, and from 0.7.12 on, Closed Beta.
- Before that, **MINOR** goes up for a new feature or other major change.
- **PATCH** goes up for fixes only.

These numbers are the tool's own, not SurrounDead game versions.

This is the Discord copy of the changelog, and the file the bot reads. Each entry is written to be pasted
into Discord as it is: the `>>>` quotes the whole post, and `-#` makes the small date line. One bullet per
line, and sections are Added, Changed, Fixed or Removed. `tests/test_changelog.py` checks the format. This
log is for the maintainer and staff, so write it technically, and leave out anything security-related.

`CHANGELOG.md` is the plain-markdown version for GitHub. It is generated from this file by `make changelog`,
so edit this one and regenerate.

>>> # Feedback Bot v0.7.16
-# January 1, 2027 · Closed Beta

## Added
- `/refresh-report-panel message:<link>` (`bot/report_entry_refresh.py`, Ban Members only) edits the public report buttons message in place to the current text and buttons, so a wording change no longer means reposting it. It only edits the bot's own message that carries the `report:start:` buttons, never one in the report cards channel, and stores and logs nothing.

>>> # Feedback Bot v0.7.15
-# January 1, 2027 · Closed Beta

## Added
- `Who sent this?` button on a full report (`bot/card_who.py`, ids like `card:who:12`). Only people with Ban Members can use it. It replies privately, in a message only that moderator sees, with the reporter as a silent Discord mention. Nothing is written to the card or a channel, nothing is logged, and once the reporter's ID is removed (purge or `/forget-me`) it says nobody is linked.

## Changed
- `PRIVACY.md`, the About card and `AGENTS.md` say that moderators can see who sent a report through that button, for follow-up and misuse, and that the development team and the dashboard do not see it. Before, only the maintainer could.

>>> # Feedback Bot v0.7.14
-# January 1, 2027 · Closed Beta

## Added
- A denied report is deleted 72 hours after it is denied (`bot/denied_purge.py`, run every 30 minutes). The bot deletes the card and screenshot messages in Discord first, then the rows. If a message cannot be deleted, that report is kept and tried again on the next run. `Undo` within the 72 hours cancels it.
- Migration `014_denied_purge.sql`: `delete_denied_reports(ids, retention)`, the only function the bot may run. It deletes only reports that are `invalid`, closed longer ago than `retention`, and not the original of a duplicate, and it removes a reporter left with no reports.

## Changed
- `PRIVACY.md` (effective January 1, 2027) and the bot's About card say that staff review each report, that only approved reports reach the dashboard, and that a denied report is deleted after 72 hours. `README.md`, `DEPLOY.md` and `AGENTS.md` state the same number.

>>> # Feedback Bot v0.7.13
-# January 1, 2027 · Closed Beta

## Added
- `Approve`, `Deny` and `Undo` buttons on staff cards (`bot/card_triage.py`, ids like `card:approve:12`). Approve sets the report to `triaged`, Deny to `invalid`, and Undo puts either back to `new`. Only people with Ban Members can press them, and two presses at once cannot overwrite each other.
- The card shows `Awaiting triage`, `Approved` or `Denied`, and keeps it when opened with `Full report`.
- Migration `013_triage.sql`: the bot may change `reports.status` and no other column of a report.

## Changed
- `dashboard_reports` shows only reports that are not `new` or `invalid`, so pending and denied reports never reach the dev team. Reports already saved stay `new` until someone approves them.

>>> # Feedback Bot v0.7.12
-# January 1, 2027 · Closed Beta

## Changed
- The link on the report buttons' About card reads `Privacy` instead of `Privacy page` (`LINKS` in `bot/report_entry.py`).
- A suggestion's Location asks where the idea would go, not where it happened: the checklist hint reads `Where it would go, if it matters.` and the Location page is titled `Where would it go?`. A bug keeps `Where it happened` and `Where did it happen?` (`bot/report_pages.py`).

>>> # Feedback Bot v0.7.11
-# December 30, 2026 · pre-release

## Added
- `/post-report-panel channel:` posts About, Links, and `Report a bug` / `Suggest something` cards in a locked channel (`bot/report_entry.py`). Players report with the buttons; the bot does not change channel permissions.
- Staff cards are a sectioned report with a short view and a `Full report` / `Collapse` button (`bot/staff.py`, `bot/card_toggle.py`, ids like `card:open:12`).
- At most 5 reports per person in 24 hours (`DAILY_LIMIT`); people with Ban Members are exempt.
- The report panel is three pages: checklist, `Details`, `Location` (`bot/report_pages.py`). The bug form is two pop-ups, and `Extra detail` is optional.
- Migration `011_report_form_choices.sql`: an `active` flag on the five choice tables, `locations.category`, 43 places in three groups, version `0.8.0c`, proper-case names, and the new `What went wrong?` / `Where in the game?` lists.
- Migration `012_platform_order_and_mods.sql`: `platforms.position` and `reports.used_mods`. `dashboard_reports` gains `location_group` and `used_mods`, still with no reporter columns.

## Changed
- Only `/my-data` and `/forget-me` are open to everyone. Every other command, including `/report`, needs Ban Members (`StaffTree` in `bot/access.py`).
- Dropdowns are A to Z with `Other` last, versions newest first, and platforms Windows, Steam Deck, Linux, macOS, Other.
- Form limits are shorter (title 100, description 1,500, steps 700, expected and actual 400). Database limits are unchanged.
- Cards are sent with mentions turned off.

## Fixed
- A report with every field at its maximum length posts instead of failing.

## Removed
- `bot/labels.py` and embed cards (`report_embed`).

>>> # Feedback Bot v0.7.10
-# December 30, 2026 · pre-release

## Fixed
- Deployment configuration, no behavior change. `deploy/systemd/sdanalytics-imds-block.service` now also lets containers send DNS queries (UDP and TCP port 53) to the provider's resolver, which shares an address with the rule it installs. Image builds on the server could not resolve any name after a reboot. The rule order is the same on every start and a repeat run changes nothing.

>>> # Feedback Bot v0.7.9
-# December 29, 2026 · pre-release

## Changed
- Build configuration, no behavior change. Dependencies are listed in `requirements.in` and `requirements-dev.in` and resolved by the new `make lock` into exact, hashed `requirements.txt` and `requirements-dev.txt`. The `Dockerfile` installs with `--require-hashes --no-deps`, CI installs the dev lock the same way, and the base images in the `Dockerfile` and compose files carry digests.

>>> # Feedback Bot v0.7.8
-# December 29, 2026 · pre-release

## Changed
- Deployment configuration, no behavior change. The updater (`deploy/update.sh`, new `deploy/verify.sh`) now deploys a release only when its tag is signed by a key listed in an allowed-signers file kept outside the checkout. The path defaults to `/etc/sdbot/allowed_signers` and `UPDATE_ALLOWED_SIGNERS` in `.env` changes it.
- If the file is missing or the tag does not verify, the updater logs one line, changes nothing and tries again at the next run. It builds the exact commit that was verified.
- New `deploy/SIGNING.md` explains the setup and the rollout order. Tags must be created with `git tag -s` from now on.

>>> # Feedback Bot v0.7.7
-# December 29, 2026 · pre-release

## Changed
- Report cards and `/my-data` now show what a player typed exactly as typed. Markdown, masked links like `[text](https://...)`, `<@...>` and `<#...>` text, `@everyone` and `@here`, headings, quotes and text-direction marks are escaped by the new `bot/literal.py`, which is display only: what is saved is unchanged. Plain URLs stay clickable.
- Because the escapes take room, a very long title, description or field can now be cut a little earlier with "…". The cut never splits an escape.

>>> # Feedback Bot v0.7.6
-# December 29, 2026 · pre-release

## Changed
- `/report` allows at most 10 people with an open panel at once (`MAX_OPEN_DRAFTS` in `maintenance.py`). An 11th person gets "The bot is busy right now. Please try again in a few minutes." (ephemeral) and no panel is created. Someone who already has a panel is never counted twice: running `/report` again replaces it as before.
- A slot is freed whenever a panel closes (submit, cancel, idle expiry, `/forget-me`), so a refused person can retry as soon as one frees up. The update message still takes priority while an update is being installed.

>>> # Feedback Bot v0.7.5
-# December 29, 2026 · pre-release

## Changed
- `PRIVACY.md`: the contact address is now `privacy@rattles.dev`, and the effective date moves to December 29, 2026. No behavior change.

>>> # Feedback Bot v0.7.4
-# December 29, 2026 · pre-release

## Changed
- The report form (bug and suggestion) now says in small print that submitting stores the reporter's Discord user ID with the report, with a masked link to `PRIVACY.md`. It is the first paragraph of `draft_note()` in `report_draft.py`, above the inactivity note. The start screen is unchanged.
- The `EXPIRED` message in `report_draft.py` takes its minutes from `IDLE_TIMEOUT`, like `draft_note()`, so the text and the timer cannot drift apart.

## Removed
- `PRIVACY_CONTACT_EMAIL` is gone from `.env.example`. No code has read it since the privacy text moved to `PRIVACY.md`, so existing server `.env` files can drop the line, and leaving it does no harm.

>>> # Feedback Bot v0.7.3
-# December 29, 2026 · pre-release

## Changed
- The changelog is split in two. `CHANGELOG-DISCORD.md` keeps the Discord-ready entries and is the file the bot reads and the image ships (`CHANGELOG_PATH` in `bot/changelog.py`, `COPY` in the `Dockerfile`). Posted entries and `changelog_posts` rows are keyed by version, so nothing is reposted and no migration is needed.
- `CHANGELOG.md` is now plain Keep a Changelog markdown for GitHub (`## [0.7.3] - 2026-12-29`, `### Changed`). `make changelog` generates it from the Discord file (`changelog_md.py`), and `tests/test_changelog_markdown.py` fails if the two differ.

>>> # Feedback Bot v0.7.2
-# December 29, 2026 · pre-release

## Changed
- Display only: dropdown labels in `/report` are capitalized by the new `bot/labels.py` (`ui` is `UI`, `ui & menus` is `UI & Menus`, `enemies & ai` is `Enemies & AI`, `Steamdeck` is `Steam Deck`, `MacOS` is `macOS`). The `unspported` typo shows as `Unsupported`. Option ids, stored names and staff cards are unchanged.
- Display only: the location dropdown hides `Longdown Valley` (the whole map). The 24 places plus `Other / not listed` now fit in one dropdown. If the list ever passes 25 it splits again, and only the latest pick stays selected.
- Tests pin the one-location rule: a draft holds a single `location_id`.

>>> # Feedback Bot v0.7.1
-# December 29, 2026 · pre-release

## Changed
- The `/report` start screen (`report_panel.py`) swaps the long privacy paragraph for two lines of small text: a masked link to `PRIVACY.md`, and a note that using the bot means agreeing to the privacy policy and licensing rules (link to `LICENSE-ADDENDUM.md`). The link targets are the constants `PRIVACY_URL` and `LICENSE_URL` in `report_draft.py`.
- The report form's privacy paragraph becomes a note that the draft is cancelled and deleted after `IDLE_TIMEOUT` (15 minutes) of inactivity, and that nothing is sent or stored until Submit. `privacy_notice()` is replaced by `start_subtext()` and `draft_note()`. Retention periods are unchanged.

>>> # Feedback Bot v0.7.0
-# December 29, 2026 · pre-release

## Added
- `/forget-me` deletes your own Discord user ID from the `reporters` table after a confirmation step (`Delete my data` / `Keep it`, answered only by the person who asked, dropped after 2 minutes). Your reports stay, unlinked, and the staff cards do not change. An open `/report` draft is discarded too.
- `/my-data` shows the person who asks, privately, the reports still linked to their ID (number, type, status, date, title). It never shows the ID or anyone else's reports.
- Migration `010` lets `bot_rw` delete from `reporters`, and nothing else.

## Changed
- The `/report` privacy text and `PRIVACY.md` point to `/forget-me` and `/my-data`. Retention periods are unchanged.

>>> # Feedback Bot v0.6.12
-# December 22, 2026 · pre-release

## Changed
- `PRIVACY.md`: adds an effective date, a law reference under each heading (GDPR, UK GDPR, California), a California section with a Do Not Track statement, and where to complain in the EU, UK and California. No behavior change.

>>> # Feedback Bot v0.6.11
-# December 22, 2026 · pre-release

## Changed
- Database configuration: the bot now connects with its own limited login instead of the database's main user. Migration `009` adds the `bot_rw` group; the migration runner creates the login from the new `BOT_DB_PASSWORD` setting in `.env`. No behavior change.

>>> # Feedback Bot v0.6.10
-# December 22, 2026 · pre-release

## Changed
- The updater checks `.env` before deploying a release. If the release's compose file requires a setting (`${NAME:?...}`) that `.env` lacks or leaves empty, nothing is touched: no backup, no swap, no rollback. It reports the setting's name and deploys on its next run once the setting is added.

>>> # Feedback Bot v0.6.9
-# December 21, 2026 · pre-release

## Added
- `/set-changelog-channel` (Manage Server) chooses where release notes are posted. When a new version starts, the bot posts that version's `CHANGELOG.md` entry there once, so the post doubles as confirmation that an update landed. Choosing a channel never posts old entries on its own.
- `/backfill-changelog` posts every entry the channel hasn't had yet, oldest first. `preview` lists them without posting. A different channel (or a new server) starts empty.

## Changed
- The image now ships `CHANGELOG.md`. Migration `007` adds `changelog_channel` and `changelog_posts` (channel and message IDs only).

>>> # Feedback Bot v0.6.8
-# December 21, 2026 · pre-release

## Changed
- Updates wait until no `/report` drafts are open. The bot publishes its open-draft count (a number, no user data) and the updater retries on its next run while any are open.
- While the bot is being swapped in, `/report` replies "try again in a minute" instead of starting a draft that would be lost. Users already mid-draft are unaffected.
- Optional deploy window: set `UPDATE_WINDOW_UTC=HH:MM-HH:MM` in `.env`. `deploy/update.sh --now` bypasses the window and the long wait.
- If drafts never clear, the update proceeds after 3 hours (`UPDATE_DEFER_LIMIT_SECONDS`).

>>> # Feedback Bot v0.6.7
-# December 21, 2026 · pre-release

## Changed
- Container networking configuration. No behavior change.

>>> # Feedback Bot v0.6.6
-# December 21, 2026 · pre-release

## Fixed
- The auto-updater's pre-deploy backup failed with `oci: command not found` because `sdanalytics-update.service` had no `~/.local/bin` on its `PATH`. It now sets the same `PATH` as the backup service.

>>> # Feedback Bot v0.6.5
-# December 21, 2026 · pre-release

## Added
- `dashboard_reports` view and `dashboard_ro` role (migration `006`) for the planned dashboard. The view carries reference names and no reporter or Discord message IDs; the role is read-only, cannot log in, and can read nothing else.

>>> # Feedback Bot v0.6.4
-# December 21, 2026 · pre-release

## Changed
- Build and dependency maintenance. No behavior change.

>>> # Feedback Bot v0.6.3
-# December 19, 2026 · pre-release

## Added
- Pull-based auto-updater (`deploy/update.sh`, systemd timer every 10 minutes). It deploys the highest `vX.Y.Z` tag on `main` after taking a backup, rolls back if the bot is not running afterwards, and skips a failed tag until a newer one appears.

>>> # Feedback Bot v0.6.2
-# December 19, 2026 · pre-release

## Added
- `PRIVACY.md`: what is stored, why, retention, who can see it, and how to request removal.

## Changed
- The `/report` privacy notice now states that the user ID may also be used to handle misuse of the bot.

>>> # Feedback Bot v0.6.1
-# December 19, 2026 · pre-release

## Changed
- Production container and backup handling configuration. No behavior change.

>>> # Feedback Bot v0.6.0
-# December 19, 2026 · pre-release

## Added
- `/report`: one ephemeral panel (Components V2) for bug reports and suggestions. A checklist of a description modal, dropdowns for details and an optional screenshot; Submit enables once the required parts are filled in.
- Suggestions (`reports.kind = 'suggestion'`) with their own staff card.
- "Other / not listed" in every dropdown.
- The draft lives in memory only and expires after 15 minutes of inactivity (the timer pauses while a modal is open). Running `/report` again resumes it. Nothing is stored before Submit.

## Changed
- Reports always post to the report channel set with `/set-report-channel`, wherever `/report` was run.
- The privacy notice is shown before a draft starts, not after it is sent.
- Python dependency updates (9 packages).

## Removed
- `/bug`, replaced by `/report`.

>>> # Feedback Bot v0.5.0
-# December 14, 2026 · pre-release

## Added
- `/set-report-channel` to choose where report cards are posted.
- `/backfill` to post reports missing from that channel.

## Changed
- `DISCORD_STAFF_CHANNEL_ID` is no longer used. Migration `005` records which cards were posted.

>>> # Feedback Bot v0.4.0
-# December 12, 2026 · pre-release

## Changed
- Screenshots may also be AVIF, HEIC, GIF or BMP. All are re-encoded as PNG or JPEG, which also removes embedded metadata such as GPS position.

>>> # Feedback Bot v0.3.0
-# December 10, 2026 · pre-release

## Added
- Production hosting on a single Oracle Always Free VM, with a daily purge and nightly backups. Backups are kept for 14 days, and the bot's privacy line says so.

>>> # Feedback Bot v0.2.0
-# December 9, 2026 · pre-release

## Added
- Discord bot with `/bug`, including one optional screenshot validated by its contents.
- Game systems and map locations as separate reference lists; extra fields for reproducing a bug.
- `bugs` and `suggestions` database views.

## Fixed
- The screenshot was not being recorded on bug reports.

>>> # Feedback Bot v0.1.0
-# December 7, 2026 · pre-release

## Added
- Database for bug reports and suggestions, migration runner and tests.
