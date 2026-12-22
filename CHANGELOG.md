# Changelog

Versions are `MAJOR.MINOR.PATCH`, and each one has a git tag (`v0.5.0`).

- **1.0.0** is the full release.
- Before that, **MINOR** goes up for a new feature or other major change.
- **PATCH** goes up for fixes only.

These numbers are the tool's own, not SurrounDead game versions.

## 0.6.8 - 2026-12-22
### Changed
- Bot updates now wait until nobody is in the middle of writing a report, so an update never throws away
  your draft. If you run `/report` just as an update starts, you're asked to try again in a minute.

## 0.6.7 - 2026-12-22
### Changed
- Behind-the-scenes maintenance. Nothing changes for you.

## 0.6.6 - 2026-12-22
### Changed
- Behind-the-scenes maintenance. Nothing changes for you.

## 0.6.5 - 2026-12-21
### Added
- Groundwork for the upcoming dashboard. It's built so it can only ever show reports, never who sent them.

## 0.6.4 - 2026-12-21
### Changed
- Behind-the-scenes maintenance. Nothing changes for you.

## 0.6.3 - 2026-12-19
### Changed
- New versions of the bot now reach the server on their own shortly after they're released, so fixes show up
  faster.

## 0.6.2 - 2026-12-19
### Added
- A plain-language privacy page: what is kept, why, for how long, who can see it, and how to ask for your
  data to be removed.

### Changed
- The privacy note in `/report` now also says your ID can be used to deal with misuse of the bot.

## 0.6.1 - 2026-12-19
### Changed
- Behind-the-scenes maintenance on the hosting setup. Nothing changes for you.

## 0.6.0 - 2026-12-19
### Added
- `/report`, one command for bug reports **and** suggestions. Suggestions are new!
- A clickable panel that walks you through it: describe the problem, pick details from
  dropdowns, add a screenshot if you have one, then press Submit. Fill it in in any order,
  and you can see what's still needed before sending.
- "Other / not listed" in every dropdown, so you're never stuck without a fitting choice.
- Your draft is kept while you're working on it, even if you spend a while typing. Run
  `/report` again to pick up where you left off.

### Changed
- `/bug` is gone; use `/report` instead.
- The privacy note now shows before you start, not after you've sent your report.

## 0.5.0 - 2026-12-14
### Added
- `/set-report-channel` to choose where report cards are posted.
- `/backfill` to post reports missing from that channel.

### Changed
- `DISCORD_STAFF_CHANNEL_ID` is no longer used. Migration `005` records posted cards.

## 0.4.0 - 2026-12-12
### Changed
- Screenshots may also be AVIF, HEIC, GIF or BMP. All are re-saved as PNG or JPEG.

### Security
- Hidden image metadata, such as GPS position, is removed.

## 0.3.0 - 2026-12-10
### Added
- Production hosting with a daily purge and nightly backups.

### Changed
- Backups are kept for 14 days, and the bot's privacy line says so.

## 0.2.0 - 2026-12-09
### Added
- Discord bot with `/bug`, including one optional screenshot.
- Game systems and map locations; extra fields for reproducing a bug.

### Security
- Screenshots are checked by their contents, not their file extension.

## 0.1.0 - 2026-12-07
### Added
- Database for bug reports and suggestions, migration runner and tests.
