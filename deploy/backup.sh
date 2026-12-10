#!/usr/bin/env bash
# Nightly database backup to an Oracle Object Storage bucket.
#
# Backups contain Discord UIDs. The bucket has a lifecycle rule deleting objects
# after 14 days (see DEPLOY.md), so a purged UID is gone from every backup within
# 14 days of leaving the live database. This is what the privacy notice promises.
# No copy is kept on the VM.
#
# BACKUP_DRY_RUN=1 makes the dump and reports its size without uploading.
source "$(dirname "$0")/common.sh"

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
dump_file="$(mktemp)"
trap 'rm -f "$dump_file"' EXIT

compose exec -T db pg_dump -U "$PG_USER" -d "$PG_DB" --format=custom > "$dump_file"
size="$(wc -c < "$dump_file" | tr -d ' ')"

if [[ "${BACKUP_DRY_RUN:-0}" == "1" ]]; then
    echo "backup (dry run): dump ok, ${size} bytes, not uploaded"
    exit 0
fi

bucket="$(env_get BACKUP_BUCKET)"
# Instance principal auth: the VM proves who it is to Oracle, so no API keys are
# stored on disk. Needs the dynamic group + policy described in DEPLOY.md.
oci os object put \
    --auth instance_principal \
    --bucket-name "$bucket" \
    --name "feedback-${timestamp}.dump" \
    --file "$dump_file" \
    --no-multipart \
    --force >/dev/null
echo "backup: uploaded feedback-${timestamp}.dump (${size} bytes) to ${bucket}"
