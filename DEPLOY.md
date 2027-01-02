# Running the bot

A generic guide to running your own copy for testing. Production operations notes are kept
privately by the maintainer.

## Requirements
- Docker with Compose, and git.
- Postgres 16, which the compose files start as a container (`docker-compose.yml` for development,
  `docker-compose.prod.yml` for a server).
- A Discord bot token and a test server. Use a separate bot token for development; never run two bots on one token.

## Get the code
Clone over HTTPS (the repository is public; no deploy key or credentials are needed):

```bash
git clone https://github.com/Rattlesss/SDAnalytics.git
cd SDAnalytics
```

## Settings: `.env`
Copy `.env.example` to `.env` (gitignored) and fill in the values. Never commit it.

- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`: the database container's administrator account.
  The password is required and has no default; use a long random value (letters and digits only), for example from `openssl rand -hex 24`.
- `POSTGRES_PORT`: the local port for development only (published on `127.0.0.1`).
- `BOT_DB_PASSWORD`: the password of `sdbot`, the limited database user the bot logs in as. Migrations create it.
- `DATABASE_URL`: connection string for running the bot, scripts and tests on your own machine.
- `DISCORD_BOT_TOKEN`, `DISCORD_GUILD_ID`: the bot's token and the server it serves.
- `BACKUP_BUCKET`, `BACKUP_AGE_RECIPIENT`: where encrypted backups go and the public key that encrypts them.
- `UPDATE_WINDOW_UTC`: optional quiet-hours window for updates.
- `UPDATE_ALLOWED_SIGNERS`: server only. Where the updater finds the keys allowed to sign release tags
  (see `deploy/SIGNING.md`). Empty uses the default path.

## Start it
```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps -a
```
`migrate` should exit with code 0, `db` should be healthy and `bot` running. In Discord, run
`/set-report-channel` to choose a private staff channel, then try `/report`.

## Migrations
Numbered SQL files in `db/migrations/` are applied automatically by the `migrate` service before the bot starts.
An applied migration is never edited; add a new file instead.

## Updates
A release tag (`vX.Y.Z` on `main`) is picked up by the updater, which backs up first and rolls back if the bot does not start.
The tag must be signed by a trusted key; `deploy/SIGNING.md` explains the setup.

## Denied reports
The bot deletes a report 72 hours after staff deny it (`bot/denied_purge.py`, checked every 30 minutes): the
Discord messages first, then the rows (migration `014`). Nothing to set up on the server. If the bot cannot delete a
message it leaves that report alone and tries again on the next run.

## Backups
Backups are encrypted before they leave the server, kept off the machine, and expire after 14 days (see
[PRIVACY.md](PRIVACY.md)). The private key never lives on the server. To restore, see the maintainer's private runbook.
