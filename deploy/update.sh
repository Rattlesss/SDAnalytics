#!/usr/bin/env bash
# Update this server to the newest release: the highest vX.Y.Z tag that is on main.
# Run every few minutes by deploy/systemd/sdanalytics-update.timer. Safe to run by hand any time.
#
# The server PULLS from GitHub with its read-only deploy key. Nothing in GitHub holds a
# key or password that can reach this server.
#
# Safety rules:
#   - Only strict version tags (v1.2.3) that are part of main are ever deployed, so a tag on an
#     unreviewed branch, or a stray tag like "nightly", is ignored.
#   - A fresh backup is taken first. If the backup fails, nothing is deployed.
#   - If the bot isn't running after the update, the previous version is put back and the bad
#     release is skipped until a newer one appears (so a broken release can't rebuild in a loop).
#   - Uncommitted edits on the server stop the update instead of being overwritten.
#
# UPDATE_SETTLE_SECONDS (default 25): how long to wait before checking the bot is up.
# UPDATE_BACKUP_CMD: the backup command (default deploy/backup.sh).
# shellcheck source=common.sh
source "$(dirname "$0")/common.sh"

git_dir="$(git rev-parse --absolute-git-dir)"
state_file="${git_dir}/sdanalytics-deployed"   # inside .git, so it never shows up as a local change
failed_file="${git_dir}/sdanalytics-failed"
backup_cmd="${UPDATE_BACKUP_CMD:-${REPO_DIR}/deploy/backup.sh}"

exec 9>"${git_dir}/sdanalytics-update.lock"
if ! flock -n 9; then
    echo "update: another update is already running"
    exit 0
fi

if ! git diff --quiet || ! git diff --cached --quiet; then
    echo "error: uncommitted changes in ${REPO_DIR}; not updating (see 'git status')" >&2
    exit 1
fi

# Only fetch main and tags. A tag that was moved after the fact is refused, never overwritten.
git fetch --quiet origin '+refs/heads/main:refs/remotes/origin/main' 'refs/tags/*:refs/tags/*'

current="$(cat "$state_file" 2>/dev/null || git describe --tags --abbrev=0 HEAD 2>/dev/null || true)"
if [[ -z "$current" ]]; then
    echo "error: can't tell which version this server runs. Check out a release tag (git checkout v0.6.0) first." >&2
    exit 1
fi

newest=""
while read -r tag; do
    if git merge-base --is-ancestor "$tag" origin/main; then
        newest="$tag"
    fi
done < <(git tag --list 'v*' | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | sort -V)

if [[ -z "$newest" || "$(printf '%s\n%s\n' "$current" "$newest" | sort -V | tail -n 1)" == "$current" ]]; then
    echo "update: up to date (${current})"
    exit 0
fi
if [[ "$(cat "$failed_file" 2>/dev/null || true)" == "$newest" ]]; then
    echo "update: skipping ${newest}: it failed before. Waiting for a newer release."
    exit 0
fi

echo "update: ${current} -> ${newest}"
if ! bash -c "$backup_cmd"; then
    echo "error: backup failed; not deploying ${newest}" >&2
    exit 1
fi

bot_is_running() {
    sleep "${UPDATE_SETTLE_SECONDS:-25}"
    grep -qx bot < <(compose ps --status running --services 2>/dev/null)
}

git checkout --quiet --detach "$newest"
if compose up -d --build && bot_is_running; then
    echo "$newest" > "$state_file"
    rm -f "$failed_file"
    echo "update: now running ${newest}"
    exit 0
fi

echo "error: the bot is not running on ${newest}; rolling back to ${current}" >&2
echo "$newest" > "$failed_file"
git checkout --quiet --detach "$current"
compose up -d --build || echo "error: rollback rebuild failed too; check the server by hand" >&2
echo "note: database changes from ${newest} are not undone. Restore a backup (DEPLOY.md) if ${current} needs the old schema." >&2
exit 1
