# Deploying to Oracle Cloud (Always Free)

One small VM runs everything: Postgres, the migration runner, and the bot, in Docker.
Nothing is reachable from the internet except SSH. A daily job purges expired Discord
UIDs, and a nightly backup goes to Object Storage, encrypted, where it is deleted after 14 days.

```
┌──────────────── VM.Standard.E2.1.Micro (1 GB) ────────────────┐
│  docker compose (docker-compose.prod.yml)                      │
│    db (postgres:16)  ◄── bot ──► Discord (outgoing only)       │
│    migrate (runs once on each start)                           │
│  systemd timers: purge 03:00 UTC, backup 03:30 UTC ──► bucket  │
└────────────────────────────────────────────────────────────────┘
```

Time needed: about an hour the first time.

---

## 0. Before you start

- **Budget alert.** Billing & Cost Management → Budgets → Create budget, e.g. $1/month,
  alert at 100% of actual spend. On Pay As You Go, anything beyond Always Free is billed.
- **A backup key.** Backups contain Discord UIDs, so they are encrypted before they leave the
  server. On **your own computer** (not the server), install [age](https://github.com/FiloSottile/age)
  and run:
  ```bash
  age-keygen -pq=false -o ~/sdanalytics-backup.key
  ```
  It prints `Public key: age1...`. That public key goes in the server's `.env` (step 7); it can
  only lock backups, not open them. The key file is the **private** key: keep it somewhere safe
  and offline (a password manager, plus a second copy), and never put it on the server except
  briefly to restore. **If it is lost, every backup becomes unreadable.**
  Use `-pq=false`: newer `age-keygen` makes post-quantum keys by default, which the `age` that
  Ubuntu ships (1.1.1 on 24.04, 1.0.0 on 22.04) cannot use. If your `age-keygen` doesn't know
  that flag, leave it out; older versions already make the right kind of key.
- **Only one copy of the bot should run per token.** Stop the bot on your own machine
  once the server one is up, or the two will fight over the same commands.

## 1. Object Storage bucket for backups

1. Storage → Buckets → **Create bucket**, e.g. `sdanalytics-backups`.
   Standard tier, **no public access**, keep "Emit object events" off.
2. Open the bucket → **Lifecycle Policy Rules** → Create rule:
   - Lifecycle action: **Delete**
   - Number of days: **14**
   - No prefix filter (applies to every object)

   Backups contain Discord UIDs; this rule is what keeps the privacy promise
   ("gone from backups within 14 days of leaving the live database"). 14 days gives
   two weeks to notice a problem before the last good backup expires. If you change
   it, change the bot's privacy line and the privacy notice to match.
3. Lifecycle rules only run if Object Storage itself is allowed to delete objects.
   Identity & Security → Policies → Create policy (in the root compartment):
   ```
   Allow service objectstorage-us-ashburn-1 to manage object-family in tenancy
   ```
   (Use your own region name if it isn't us-ashburn-1.)

## 2. Network: a VCN that only allows SSH

Don't reuse `mc-vcn`: its security list likely opens the Minecraft port.

1. Networking → Virtual cloud networks → **Start VCN Wizard** → "Create VCN with
   Internet Connectivity". Name it e.g. `sdanalytics-vcn`.
2. Open the new VCN → Security Lists → the default list for the public subnet.
   Ingress rules should contain **only**:
   - TCP port 22 (SSH). Better still, set the source CIDR to your own IP (`x.x.x.x/32`)
     instead of `0.0.0.0/0`.

   Delete anything else (the wizard sometimes adds ICMP rules; those are harmless).
   Egress can stay "all", since the bot needs to reach Discord.

## 3. Create the VM

Compute → Instances → **Create instance**:

- Name: `sdanalytics`
- Image: **Canonical Ubuntu 24.04 Minimal** (x86, not aarch64). The regular 24.04 works too;
  Minimal just leaves more of the 1 GB free. 22.04 also works unchanged, but its standard
  updates end April 2027 (see TODO.md).
- Shape: **VM.Standard.E2.1.Micro** (AMD, marked "Always Free-eligible")
- Networking: `sdanalytics-vcn`, public subnet, assign a public IPv4 address
- SSH keys: upload your **public** key (`~/.ssh/id_ed25519.pub`; create one with
  `ssh-keygen -t ed25519` if you don't have one)
- Boot volume: leave the default size

After it's running, copy its **OCID** (instance details page); you need it in step 4.

## 4. Let the VM upload backups without storing keys

"Instance principals" let the VM prove its identity to Oracle, so no API key sits on disk.

1. Identity & Security → Domains → Default → **Dynamic groups** → Create:
   - Name: `sdanalytics-vm`
   - Rule: `instance.id = '<the instance OCID from step 3>'`
2. Identity & Security → Policies → Create policy (root compartment):
   ```
   Allow dynamic-group sdanalytics-vm to manage objects in tenancy where target.bucket.name = 'sdanalytics-backups'
   ```
   This lets the VM touch only that one bucket.

## 5. Set up the VM

SSH in (Ubuntu images use the `ubuntu` user):

```bash
ssh ubuntu@<public-ip>
```

**Editor and automatic security updates.** The Minimal image ships without them:

```bash
sudo apt update && sudo apt -y install micro unattended-upgrades
sudo dpkg-reconfigure -plow unattended-upgrades    # answer "Yes"
```

If any later command says "command not found", install it with `sudo apt install <name>`.

**Updates and swap** (1 GB RAM needs a safety margin):

```bash
sudo apt update && sudo apt -y upgrade
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

**Docker** (from Ubuntu's own packages):

```bash
sudo apt -y install docker.io docker-compose-v2 git pipx age    # age encrypts the backups
sudo usermod -aG docker ubuntu
```

Log out and back in so the `docker` group applies.

**OCI CLI** (for backups):

```bash
pipx install oci-cli
pipx ensurepath
```

Log out and back in again, then check the VM can see the bucket:

```bash
oci os object list --auth instance_principal --bucket-name sdanalytics-backups
```

An empty list (`"data": []`) means it works. A 404 or "NotAuthorized" means step 4
isn't right yet (policies can take a minute to apply).

## 6. Get the code

The repo is private, so give the VM a **read-only deploy key**:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/github_deploy -N "" -C "sdanalytics-vm"
cat ~/.ssh/github_deploy.pub
```

On GitHub: repo → Settings → Deploy keys → Add deploy key → paste it, leave
**"Allow write access" unchecked**. Then on the VM:

```bash
cat >> ~/.ssh/config <<'EOF'
Host github.com
    IdentityFile ~/.ssh/github_deploy
EOF
git clone git@github.com:<your-github-user>/SDAnalytics.git ~/SDAnalytics
cd ~/SDAnalytics
```

## 7. Secrets: `.env`

```bash
cp .env.example .env
chmod 600 .env
openssl rand -hex 24      # use this as POSTGRES_PASSWORD
openssl rand -hex 24      # and a different one as BOT_DB_PASSWORD
micro .env
```

Set:
- `POSTGRES_USER=feedback`, `POSTGRES_PASSWORD=<the random value>`, `POSTGRES_DB=feedback`
- `BOT_DB_PASSWORD=<the second random value>`: the bot logs in as its own limited database user
  (`sdbot`), never as `POSTGRES_USER`. The migration step creates that user from this password.
- `DISCORD_BOT_TOKEN`, `DISCORD_GUILD_ID`
- `BACKUP_BUCKET=sdanalytics-backups`
- `BACKUP_AGE_RECIPIENT=age1...` (the **public** key from step 0; starts `age1`, about 60 characters)

`DATABASE_URL` and `POSTGRES_PORT` aren't used on the server.

**Upgrading a server from 0.6.10 or earlier.** Add `BOT_DB_PASSWORD=` (a new `openssl rand -hex 24`)
to `.env` *before* tagging the release that needs it. If it's missing, the updater changes nothing and
says `needs BOT_DB_PASSWORD in .env first`; add it and the next run deploys. After the deploy, check the login:

```bash
docker compose -f docker-compose.prod.yml exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\du sdbot"'
docker compose -f docker-compose.prod.yml exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\drg sdbot"'
docker compose -f docker-compose.prod.yml exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select usename, count(*) from pg_stat_activity where datname = current_database() group by 1"'
```

The first should list `sdbot` with no "Superuser" (and `10 connections`). The second should show `sdbot` as a
member of `bot_rw` (Postgres 16's `\du` no longer lists memberships, so use `\drg`). The third should show the
bot connected as `sdbot`; a row for your own database user is just your `psql` session. To change the password later, edit `.env`, then run
`docker compose -f docker-compose.prod.yml run --rm migrate` and `docker compose -f docker-compose.prod.yml up -d`.

## 8. Start it

```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps -a
docker compose -f docker-compose.prod.yml logs -f bot     # Ctrl+C to stop watching
```

Expect `migrate` to show **Exited (0)**, `db` **healthy**, `bot` **running**, and the
bot log to end with `commands synced`. In Discord, run `/set-report-channel` to choose
a private staff channel (and `/backfill` if reports already exist), then try `/report`.

Optionally run `/set-changelog-channel` to choose where release notes go, then `/backfill-changelog`
to post the earlier ones (`preview` shows what it would post first). From then on, each release
posts its own entry once the new version is running: if a release you tagged hasn't shown up there
after about 10 minutes, the update didn't land, so check `docker compose logs bot`.

Check memory once it's settled: `free -h` and `docker stats --no-stream`.

## 9. Daily purge and nightly backup

```bash
sudo cp deploy/systemd/sdanalytics-*.service deploy/systemd/sdanalytics-*.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now sdanalytics-purge.timer sdanalytics-backup.timer
```

Run each once now to check they work:

```bash
sudo systemctl start sdanalytics-purge.service  && journalctl -u sdanalytics-purge  -n 5 --no-pager
sudo systemctl start sdanalytics-backup.service && journalctl -u sdanalytics-backup -n 5 --no-pager
systemctl list-timers 'sdanalytics-*'
```

The backup should appear in the bucket as `feedback-<timestamp>.dump.age`, and disappear on
its own after 14 days. To test the encryption without uploading anything:
`BACKUP_DRY_RUN=1 deploy/backup.sh` should end with `dump ok and encrypted`.

Backups made before encryption was added are plain files named `*.dump`. They expire from
the bucket within 14 days of the upgrade; until then restore them with `--allow-plain`.

---

## Day-to-day

**Deploy an update:** automatic. Every 10 minutes the server looks for a new release: the highest
`vX.Y.Z` tag that is part of `main`. If there is one it takes a backup, switches to that tag and
rebuilds. If the bot isn't running afterwards it puts the previous version back and skips that release
until a newer one appears. Tags on other branches, and tags that aren't `vX.Y.Z`, are ignored. **Creating
a release tag therefore deploys it within about 10 minutes.** A failed backup stops the deploy.

Set it up once. First put the server on the newest release by hand, so the timer starts from a known version
(use the newest tag from `git tag --list 'v*' | sort -V | tail -1`, e.g. `v0.6.2`):

```bash
cd ~/SDAnalytics && git fetch --tags && git checkout v0.6.2     # use the real newest tag
docker compose -f docker-compose.prod.yml up -d --build
sudo cp deploy/systemd/sdanalytics-update.service deploy/systemd/sdanalytics-update.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now sdanalytics-update.timer
sudo systemctl start sdanalytics-update.service && journalctl -u sdanalytics-update -n 20 --no-pager
```

**Keep containers away from Oracle's metadata service** (one-time; the updater can't install units):

```bash
sudo cp deploy/systemd/sdanalytics-imds-block.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now sdanalytics-imds-block.service
```

Check: from the bot container, a connection to `169.254.169.254:80` should time out (see
`tests/test_imds_block.py` for why). The server's own backups are not affected.

Watch it: `journalctl -u sdanalytics-update -n 50 --no-pager` and `systemctl list-timers 'sdanalytics-*'`.
Pause it: `sudo systemctl disable --now sdanalytics-update.timer`. Don't edit files on the server:
uncommitted changes stop the update on purpose.

**It never cuts anyone off mid-report.** Drafts live only in the bot's memory (nothing is saved before
Submit), so a restart would throw them away. Before swapping, the updater asks the bot how many drafts are open
(a number, never who) and waits for zero; if some are open it simply tries again at its next run. In the few
seconds around the swap, people who start `/report` are told to try again in a minute. If drafts never clear,
it updates anyway after 3 hours (`UPDATE_DEFER_LIMIT_SECONDS`), because a fix must not wait forever.

**Quiet hours (optional).** Add `UPDATE_WINDOW_UTC=03:00-05:00` (UTC, `HH:MM-HH:MM`, may cross midnight) to `.env`
and updates only happen inside it. A typo stops updates with a clear message instead of guessing. To update
right now regardless of the window, run `deploy/update.sh --now`. It still lets open drafts finish (up to
`UPDATE_DRAIN_GRACE_SECONDS`, default 120) before swapping.

**New settings.** A release can need a new line in `.env` (the notes for that release say which). If
it isn't there yet, the updater changes nothing: it prints `error: vX.Y.Z needs NAME in .env first`
(see `journalctl -u sdanalytics-update.service -n 20`), and the next run deploys the release once you
have added it. Nothing is rebuilt, backed up or rolled back in the meantime.

The first release that has this can't protect itself: the bot it replaces doesn't report a draft count yet, so
the updater treats the count as unknown and goes ahead. Tag that one at a quiet time.

Manual update, if you ever want one: `cd ~/SDAnalytics && deploy/update.sh`.

If a release rolled back, the journal says so. Database changes from the failed release stay applied; if the old
version can't cope with them, restore a backup (below).

New migrations apply automatically before the bot restarts.

**Logs:** `docker compose -f docker-compose.prod.yml logs --tail 100 bot`

**Restore a backup** (replaces the current database):

```bash
oci os object list --auth instance_principal --bucket-name sdanalytics-backups
oci os object get --auth instance_principal --bucket-name sdanalytics-backups \
    --name feedback-<timestamp>.dump.age --file feedback-<timestamp>.dump.age
scp ~/sdanalytics-backup.key ubuntu@<public-ip>:~/restore.key    # from your own computer
deploy/restore.sh feedback-<timestamp>.dump.age ~/restore.key
shred -u ~/restore.key                                           # on the server, straight after
```

The script checks the key and file first, then stops the bot, restores, restarts it, runs
the purge (the backup may hold UIDs that have expired since), and deletes the downloaded
file. Nothing readable is written to disk. A harmless "could be decrypted by a future quantum
computer" warning can appear; it is about the key type and does not stop anything.
For an old unencrypted backup: `deploy/restore.sh --allow-plain feedback-<timestamp>.dump`.

**If Oracle ever removes the VM:** create a new one (steps 2–8), then restore the
latest backup (you'll need your private backup key). Backups only go back 14 days, so don't wait.

**Shutting the project down for good:** `deploy/purge.sh` won't remove everything;
run `docker compose -f docker-compose.prod.yml exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "DELETE FROM reporters;"'`,
then delete the bucket's objects (or wait 14 days).
