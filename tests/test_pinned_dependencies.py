"""Everything that gets installed or pulled is pinned to an exact, hash-checked version.

The image is built on the server at deploy time, so a loose range or a moving tag would let a new
release (or a look-alike one) in unreviewed. `make lock` rewrites the lock files from the `.in` files.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LOCKS = ["requirements.txt", "requirements-dev.txt"]
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")


def entries(name):
    """Each requirement of a lock file, joined with its continuation lines."""
    text = (ROOT / name).read_text(encoding="utf-8").replace("\\\n", " ")
    return [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]


@pytest.mark.parametrize("name", LOCKS)
def test_every_requirement_is_an_exact_version_with_hashes(name):
    found = entries(name)
    assert found
    for line in found:
        assert re.match(
            r"^[A-Za-z0-9._-]+==[^\s;=<>~!]+(\s*;[^-]*)?\s+--hash=sha256:[0-9a-f]{64}(\s+--hash=sha256:[0-9a-f]{64})*$",
            line,
        ), line


@pytest.mark.parametrize("name", LOCKS)
def test_no_requirement_comes_from_a_url_or_a_path(name):
    assert not [e for e in entries(name) if "://" in e.split(" --hash")[0] or e.startswith(("-e", "git+"))]


def test_the_dockerfile_installs_only_what_is_locked():
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert "pip install --no-cache-dir --require-hashes --no-deps -r requirements.txt" in dockerfile


def test_the_lock_inputs_exist_and_make_lock_builds_both_locks():
    makefile = (ROOT / "Makefile").read_text()
    for name in ["requirements", "requirements-dev"]:
        assert (ROOT / f"{name}.in").exists()
        assert f"-o {name}.txt {name}.in" in makefile


def image_references():
    lines = [("Dockerfile", ln) for ln in (ROOT / "Dockerfile").read_text().splitlines()]
    for compose in sorted(ROOT.glob("docker-compose*.yml")):
        lines += [(compose.name, ln) for ln in compose.read_text().splitlines()]
    refs = []
    for name, line in lines:
        match = re.match(r"\s*(?:FROM\s+(\S+)|image:\s*(\S+))", line)
        if match:
            refs.append((name, match.group(1) or match.group(2)))
    return refs


def test_every_base_image_is_pinned_by_digest():
    refs = image_references()
    assert len(refs) >= 3  # the Dockerfile and both compose files' databases
    for name, ref in refs:
        assert DIGEST.search(ref), f"{name}: {ref}"
