#!/usr/bin/env bash
# Restore the database from a backup file. This REPLACES the current database contents.
#
#   deploy/restore.sh feedback-20261210T033000Z.dump.age /path/to/private.key
#   AGE_IDENTITY_FILE=/path/to/private.key deploy/restore.sh feedback-....dump.age
#   deploy/restore.sh --allow-plain feedback-20261210T033000Z.dump    # old, unencrypted backup
#
# Download the file first, e.g.:
#   oci os object get --auth instance_principal --bucket-name <bucket> --name <name> --file <name>
# The private key is never kept on this server: copy it here only for the restore
# and delete it straight afterwards. The backup is decrypted as a stream, so no
# readable copy is written to disk.
# shellcheck source=common.sh
source "$(dirname "$0")/common.sh"

allow_plain=0
if [[ "${1:-}" == "--allow-plain" ]]; then
    allow_plain=1
    shift
fi
file="${1:?usage: deploy/restore.sh [--allow-plain] <backup file> [private key file]}"
identity="${2:-${AGE_IDENTITY_FILE:-}}"
[[ -f "$file" ]] || { echo "error: ${file} not found" >&2; exit 1; }

if head -c 21 "$file" | cmp -s - <(printf '%s' 'age-encryption.org/v1'); then
    encrypted=1
    if [[ -z "$identity" || ! -r "$identity" ]]; then
        echo "error: this backup is encrypted. Give the private key file as the second argument" >&2
        echo "       or set AGE_IDENTITY_FILE." >&2
        exit 1
    fi
else
    encrypted=0
    if (( ! allow_plain )); then
        echo "error: ${file} is not encrypted. Backups made since 0.6.1 are." >&2
        echo "       If this is an older backup, run again with --allow-plain." >&2
        exit 1
    fi
fi

read -r -p "Replace the database with ${file}? Type 'restore' to continue: " answer
[[ "$answer" == "restore" ]] || { echo "aborted"; exit 1; }

open_backup() {
    if (( encrypted )); then age -d -i "$identity" "$file"; else cat "$file"; fi
}
# Check the key fits and the file is intact BEFORE stopping the bot or touching the database.
if ! open_backup > /dev/null; then
    echo "error: could not read the backup (wrong key or damaged file). Nothing was changed." >&2
    exit 1
fi

compose stop bot
open_backup | compose exec -T db pg_restore -U "$PG_USER" -d "$PG_DB" --clean --if-exists --no-owner
compose start bot
echo "restored ${file}"
# Run the purge right away: the backup may hold UIDs that have since expired.
"$(dirname "$0")/purge.sh"
rm -f "$file"
echo "deleted local copy of ${file}"
if (( encrypted )); then
    echo "reminder: delete the private key from this server now (${identity})."
fi
