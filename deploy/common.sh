# Shared helpers for the deploy scripts. Sourced, not run.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

# Read one KEY=value from .env without executing the file.
env_get() {
    local value
    value="$(grep -E "^$1=" .env | tail -n 1 | cut -d= -f2-)"
    if [[ -z "$value" ]]; then
        echo "error: $1 is not set in .env" >&2
        exit 1
    fi
    printf '%s' "$value"
}

compose() {
    docker compose -f docker-compose.prod.yml "$@"
}

PG_USER="$(env_get POSTGRES_USER)"
PG_DB="$(env_get POSTGRES_DB)"
