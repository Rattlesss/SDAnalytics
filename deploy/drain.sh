# shellcheck shell=bash
# shellcheck disable=SC2154  # deferred_file is set by update.sh, which sources this file
# Helpers for update.sh so a new version is swapped in at a quiet moment. Sourced, not run.
#
# The running bot reports its state through two files in its own private /run/sdbot
# (see src/feedback_pipeline/bot/maintenance.py): how many /report drafts are open, and a flag
# that makes new /report runs say "try again in a minute". Drafts live only in the bot's memory,
# so a swap while one is open would throw it away.

OPEN_DRAFTS_FILE=/run/sdbot/sdbot-open-drafts
DRAINING_FILE=/run/sdbot/sdbot-draining

bot_exec() {
    compose exec -T bot "$@" 2>/dev/null
}

# How many drafts are open: a number, or "unknown" (an older bot, a stopped bot, a garbled file).
open_drafts() {
    local count
    count="$(bot_exec cat "$OPEN_DRAFTS_FILE" || true)"
    if [[ "$count" =~ ^[0-9]+$ ]]; then printf '%s' "$count"; else printf unknown; fi
}

drafts_are_open() {
    local count
    count="$(open_drafts)"
    [[ "$count" =~ ^[0-9]+$ && "$count" -gt 0 ]]
}

close_door() { bot_exec touch "$DRAINING_FILE" || true; }
reopen_door() { bot_exec rm -f "$DRAINING_FILE" || true; }

# Wait up to $1 seconds for the open drafts to finish. Succeeds when none are left.
wait_for_quiet() {
    local deadline=$((SECONDS + $1))
    while drafts_are_open; do
        if ((SECONDS >= deadline)); then return 1; fi
        sleep "${UPDATE_DRAIN_POLL_SECONDS:-5}"
    done
}

# Succeeds if we have been waiting for a quiet moment longer than UPDATE_DEFER_LIMIT_SECONDS
# (default 3 hours). The first call starts the clock; a successful update resets it.
waited_too_long() {
    local now first
    now="$(date +%s)"
    first="$(cat "$deferred_file" 2>/dev/null || true)"
    if ! [[ "$first" =~ ^[0-9]+$ ]]; then
        first="$now"
        echo "$now" > "$deferred_file"
    fi
    ((now - first >= ${UPDATE_DEFER_LIMIT_SECONDS:-10800}))
}

bad_window() {
    echo "error: UPDATE_WINDOW_UTC in .env must look like 03:00-05:00 (UTC hours, may cross midnight); got '$1'" >&2
    exit 1
}

minutes_of() { # "HH:MM" -> minutes since midnight, or failure if it isn't a time of day
    local hh="${1%:*}" mm="${1#*:}"
    [[ "$hh" =~ ^[0-9]{2}$ && "$mm" =~ ^[0-9]{2}$ ]] || return 1
    ((10#$hh < 24 && 10#$mm < 60)) || return 1
    echo $((10#$hh * 60 + 10#$mm))
}

# Succeeds if it is inside the quiet hours in .env (UPDATE_WINDOW_UTC=HH:MM-HH:MM). No window = always.
in_deploy_window() {
    local window start end now
    window="$(env_get_optional UPDATE_WINDOW_UTC)"
    if [[ -z "$window" ]]; then return 0; fi
    start="$(minutes_of "${window%-*}")" || bad_window "$window"
    end="$(minutes_of "${window#*-}")" || bad_window "$window"
    if ((start == end)); then bad_window "$window"; fi
    now="$(minutes_of "${UPDATE_CLOCK_UTC:-$(date -u +%H:%M)}")"
    if ((start < end)); then
        ((now >= start && now < end))
    else
        ((now >= start || now < end))
    fi
}
