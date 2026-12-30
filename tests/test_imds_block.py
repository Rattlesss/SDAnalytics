"""Containers must not be able to reach the cloud instance metadata service (169.254.169.254).

The server proves its identity to the provider through that service (that is how backups reach the bucket
with no stored keys). Only the host's backup job needs it. If the bot were ever compromised, it must
not be able to borrow the server's identity, so a firewall rule drops container traffic to it.
Docker rebuilds its firewall chains when it restarts, so a one-off rule would not last: this unit
puts the rule back whenever Docker starts.
"""

from __future__ import annotations

from pathlib import Path

UNIT = Path(__file__).resolve().parent.parent / "deploy" / "systemd" / "sdanalytics-imds-block.service"
IMDS = "169.254.169.254"


def text() -> str:
    return UNIT.read_text()


def test_unit_exists():
    assert UNIT.is_file()


def test_rule_drops_container_traffic_to_the_metadata_service():
    # DOCKER-USER is the chain Docker reserves for the admin's rules; it only sees container traffic,
    # so the host's own backups (which leave through OUTPUT) are unaffected.
    assert f"-I DOCKER-USER -d {IMDS} -j DROP" in text()


def test_rule_is_only_added_once():
    assert f"iptables -C DOCKER-USER -d {IMDS} -j DROP" in text()


def test_rule_comes_back_when_docker_restarts():
    body = text()
    assert "After=docker.service" in body
    assert "Requires=docker.service" in body
    assert "PartOf=docker.service" in body  # restarts this unit whenever Docker restarts


def test_rule_is_applied_at_boot_and_stays_marked_active():
    body = text()
    assert "WantedBy=multi-user.target" in body
    assert "RemainAfterExit=yes" in body
    assert "Type=oneshot" in body
