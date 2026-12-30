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


def exec_lines() -> list[str]:
    return [line for line in text().splitlines() if line.startswith("ExecStart=")]


def test_containers_may_still_ask_dns_for_names():
    # The provider's DNS resolver lives at the same address as the metadata service. Without these
    # rules every container lookup (pip during a build, the bot reaching Discord) times out.
    body = text()
    for proto in ("udp", "tcp"):
        rule = f"-d {IMDS} -p {proto} --dport 53 -j ACCEPT"
        assert f"iptables -C DOCKER-USER {rule}" in body
        assert f"iptables -I DOCKER-USER {rule}" in body


def test_only_dns_is_let_through():
    accepts = [line for line in exec_lines() if "-j ACCEPT" in line.replace("iptables -C", "")]
    assert len(accepts) == 2
    assert all("--dport 53" in line for line in accepts)
    assert f"-d {IMDS} -j ACCEPT" not in text()  # never a blanket allow


def test_drop_is_added_before_the_dns_rules_so_they_sit_above_it():
    # Every rule is inserted at the top, so the last one added is checked first. Docker's own chain
    # ends in RETURN, which is why the DROP is inserted too and not appended.
    lines = exec_lines()
    drop = next(i for i, line in enumerate(lines) if "-j DROP" in line)
    accepts = [i for i, line in enumerate(lines) if "-j ACCEPT" in line]
    assert accepts and all(drop < i for i in accepts)
