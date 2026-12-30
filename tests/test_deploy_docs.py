"""DEPLOY.md stays a generic guide that matches .env.example and the compose files, and gives nothing away."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEPLOY = (ROOT / "DEPLOY.md").read_text(encoding="utf-8")
ENV_EXAMPLE = (ROOT / ".env.example").read_text(encoding="utf-8")
DEV_COMPOSE = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")


def env_names():
    return re.findall(r"^#?\s*([A-Z][A-Z0-9_]+)=", ENV_EXAMPLE, re.MULTILINE)


def test_every_setting_in_env_example_is_explained():
    names = set(env_names())
    assert {"POSTGRES_PASSWORD", "BOT_DB_PASSWORD", "DISCORD_BOT_TOKEN", "BACKUP_AGE_RECIPIENT"} <= names
    for name in names:
        assert f"`{name}`" in DEPLOY, f"DEPLOY.md should explain {name}"


def test_deploy_md_lists_no_setting_that_env_example_dropped():
    """The reverse check: a setting removed from .env.example must not linger in the guide."""
    section = DEPLOY.split("## Settings: `.env`")[1].split("\n## ")[0]
    listed = set(re.findall(r"`([A-Z][A-Z0-9_]{3,})`", section))
    assert listed - set(env_names()) == set(), "DEPLOY.md lists settings that .env.example no longer has"


def test_clone_is_over_https_with_no_deploy_key():
    assert "git clone https://github.com/" in DEPLOY
    assert "deploy key" not in DEPLOY.lower().replace("no deploy key", "")


def test_it_gives_away_nothing_about_the_server():
    lowered = DEPLOY.lower()
    for word in (
        "oracle",
        "ubuntu",
        "ssh",
        "ocid",
        "region",
        "bucket name",
        "sdanalytics-backups",
        "minecraft",
        "/home/",
    ):
        assert word not in lowered, word
    assert not re.search(r"\d+\.\d+\.\d+\.\d+", DEPLOY.replace("127.0.0.1", ""))  # no IP addresses
    assert "every 10 minutes" not in lowered


def test_the_backup_retention_matches_the_privacy_notice():
    assert "14 days" in DEPLOY and "14 days" in (ROOT / "PRIVACY.md").read_text(encoding="utf-8")


def test_dev_database_is_only_reachable_from_this_machine_and_needs_a_password():
    assert '"127.0.0.1:${POSTGRES_PORT' in DEV_COMPOSE
    assert "${POSTGRES_PASSWORD:?" in DEV_COMPOSE


def test_env_example_ships_no_guessable_password():
    line = next(x for x in ENV_EXAMPLE.splitlines() if x.startswith("POSTGRES_PASSWORD="))
    assert line == "POSTGRES_PASSWORD="
    assert "change-me" not in ENV_EXAMPLE
    assert "sdanalytics-backups" not in ENV_EXAMPLE
