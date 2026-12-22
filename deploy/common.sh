# shellcheck shell=bash
# Shared helpers for the deploy scripts. Sourced, not run.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

# Read one KEY=value from .env without executing the file.
env_get() {
    local value
    # "|| true": a missing key must reach the message below, not end the script silently.
    value="$(grep -E "^$1=" .env | tail -n 1 | cut -d= -f2- || true)"
    if [[ -z "$value" ]]; then
        echo "error: $1 is not set in .env" >&2
        exit 1
    fi
    printf '%s' "$value"
}

compose() {
    docker compose -f docker-compose.prod.yml "$@"
}

# shellcheck disable=SC2034  # used by the scripts that source this file
PG_USER="$(env_get POSTGRES_USER)"
# shellcheck disable=SC2034
PG_DB="$(env_get POSTGRES_DB)"

# Like env_get, but a missing key just gives an empty string.
env_get_optional() {
    grep -E "^$1=" .env 2>/dev/null | tail -n 1 | cut -d= -f2- || true
}

# Settings a release's compose file insists on (${NAME:?message}) that .env doesn't have, or has empty.
# Reads the release's own file (not what is checked out now), skips comments, prints names only.
missing_settings() {
    local name
    { git show "$1:docker-compose.prod.yml" | grep -v '^[[:space:]]*#' | grep -oE '\$\{[A-Z][A-Z0-9_]*:\?' || true; } |
        tr -cd 'A-Z0-9_\n' | sort -u |
        while read -r name; do
            [[ -n "$(env_get_optional "$name")" ]] || echo "$name"
        done
}
