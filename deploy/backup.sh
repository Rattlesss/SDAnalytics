#!/usr/bin/env bash
# Nightly encrypted database backup to an Oracle Object Storage bucket.
#
# Backups contain Discord UIDs, so the dump is encrypted with `age` as it is made:
# no readable copy is ever written to the VM or the bucket. Only the PUBLIC key
# (BACKUP_AGE_RECIPIENT in .env) lives on the server. The private key stays with
# the owner, offline (see DEPLOY.md). The bucket has a lifecycle rule deleting
# objects after 14 days, so a purged UID is gone from every backup within 14 days
# of leaving the live database. This is what the privacy notice promises.
# No copy is kept on the VM.
#
# BACKUP_DRY_RUN=1 makes and encrypts the dump and reports its size without uploading.
# shellcheck source=common.sh
source "$(dirname "$0")/common.sh"

if [[ "${BACKUP_DRY_RUN:-0}" == "1" ]]; then
    recipient="$(grep -E '^BACKUP_AGE_RECIPIENT=' .env | tail -n 1 | cut -d= -f2- || true)"
    if [[ -z "$recipient" ]]; then
        echo "warning: BACKUP_AGE_RECIPIENT is not set in .env; testing with a throwaway key." >&2
        echo "warning: a real backup would fail until it is set (see DEPLOY.md)." >&2
        recipient="$(age-keygen 2>/dev/null | sed -n 's/^# public key: //p')"
    fi
else
    recipient="$(env_get BACKUP_AGE_RECIPIENT)"
fi

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup_file="$(mktemp)"
trap 'rm -f "$backup_file"' EXIT

# The dump goes straight into age, so nothing readable touches the disk.
compose exec -T db pg_dump -U "$PG_USER" -d "$PG_DB" --format=custom \
    | age -r "$recipient" > "$backup_file"

# Never upload something that isn't encrypted, whatever went wrong above.
if ! head -c 21 "$backup_file" | cmp -s - <(printf '%s' 'age-encryption.org/v1'); then
    echo "error: the backup is not encrypted; nothing was uploaded" >&2
    exit 1
fi
size="$(wc -c < "$backup_file" | tr -d ' ')"

if [[ "${BACKUP_DRY_RUN:-0}" == "1" ]]; then
    echo "backup (dry run): dump ok and encrypted, ${size} bytes, not uploaded"
    exit 0
fi

bucket="$(env_get BACKUP_BUCKET)"
name="feedback-${timestamp}.dump.age"
# Instance principal auth: the VM proves who it is to Oracle, so no API keys are
# stored on disk. Needs the dynamic group + policy described in DEPLOY.md.
oci os object put \
    --auth instance_principal \
    --bucket-name "$bucket" \
    --name "$name" \
    --file "$backup_file" \
    --no-multipart \
    --force >/dev/null
echo "backup: uploaded ${name} (${size} bytes) to ${bucket}"
