#!/usr/bin/env bash
# Delete Discord UIDs that are past their retention window (see purge_resolved_pii()).
# Run daily by deploy/systemd/sdanalytics-purge.timer. Safe to run by hand any time.
# shellcheck source=common.sh
source "$(dirname "$0")/common.sh"

deleted="$(compose exec -T db psql -U "$PG_USER" -d "$PG_DB" -v ON_ERROR_STOP=1 -tAc \
    "SELECT purge_resolved_pii();")"
echo "purge: removed ${deleted} reporter(s)"
