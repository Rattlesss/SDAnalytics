#!/usr/bin/env bash
# Restore the database from a backup file:  deploy/restore.sh feedback-20261210T033000Z.dump
# Download the file first, e.g.:
#   oci os object get --auth instance_principal --bucket-name <bucket> --name <name> --file <name>
# This REPLACES the current database contents.
source "$(dirname "$0")/common.sh"

file="${1:?usage: deploy/restore.sh <backup.dump>}"
read -r -p "Replace the database with ${file}? Type 'restore' to continue: " answer
[[ "$answer" == "restore" ]] || { echo "aborted"; exit 1; }

compose stop bot
compose exec -T db pg_restore -U "$PG_USER" -d "$PG_DB" --clean --if-exists --no-owner < "$file"
compose start bot
echo "restored ${file}"
# Run the purge right away: the backup may hold UIDs that have since expired.
"$(dirname "$0")/purge.sh"
rm -f "$file"
echo "deleted local copy of ${file}"
