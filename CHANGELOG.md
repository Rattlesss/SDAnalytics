# Changelog

Versions are `MAJOR.MINOR.PATCH`, and each one has a git tag (`v0.5.0`).

- **1.0.0** is the full release.
- Before that, **MINOR** goes up for a new feature or other major change.
- **PATCH** goes up for fixes only.

These numbers are the tool's own, not SurrounDead game versions.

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
