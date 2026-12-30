"""deploy/update.sh only deploys release tags signed by a key in the server's allowed-signers file.

Real ssh-keygen keys and real signed tags: nothing here is faked. Every refusal must leave the server
untouched (no backup, no rebuild, no checkout) so the next run simply tries again.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from deploy_world import allowed_signers_line, git, make_key, signed_tag

ROOT = Path(__file__).resolve().parent.parent


def untouched(world):
    return world.version() == "v0.6.0" and world.calls() == []


def test_ssh_keygen_is_available():
    # Without it no signature can be made or checked, so this must fail loudly, never skip.
    assert shutil.which("ssh-keygen")


def test_a_correctly_signed_release_deploys(world):
    result = world.update()
    assert result.returncode == 0, result.stderr
    assert world.version() == "v0.6.1"


def test_an_unsigned_release_is_refused(world):
    git(world.work, "checkout", "-q", "main")
    git(world.work, "commit", "-q", "--allow-empty", "-m", "unsigned")
    git(world.work, "tag", "-a", "-m", "v0.6.2", "v0.6.2")  # annotated, but no signature
    git(world.work, "push", "-q", "origin", "main", "--tags")
    result = world.update()
    assert result.returncode == 1 and "not signed by an allowed key" in result.stderr
    assert world.version() == "v0.6.0" and world.calls() == []  # and it does not fall back to v0.6.1


def test_a_lightweight_tag_is_refused(world):
    git(world.work, "checkout", "-q", "main")
    git(world.work, "commit", "-q", "--allow-empty", "-m", "light")
    git(world.work, "tag", "v0.6.2")
    git(world.work, "push", "-q", "origin", "main", "--tags")
    assert world.update().returncode == 1 and untouched(world)


def test_a_tag_signed_by_another_key_is_refused(world, tmp_path):
    stranger = make_key(tmp_path, "stranger")
    git(world.work, "checkout", "-q", "main")
    git(world.work, "commit", "-q", "--allow-empty", "-m", "forged")
    signed_tag(world.work, "v0.6.2", stranger)
    git(world.work, "push", "-q", "origin", "main", "--tags")
    result = world.update()
    assert result.returncode == 1 and "not signed by an allowed key" in result.stderr
    assert world.version() == "v0.6.0" and world.calls() == []


def test_a_missing_allowed_signers_file_refuses_everything(world):
    world.allowed.unlink()
    result = world.update()
    assert result.returncode == 1 and "allowed signers file" in result.stderr
    assert untouched(world)


def test_an_empty_allowed_signers_file_refuses_everything(world):
    world.allowed.write_text("")
    assert world.update().returncode == 1 and untouched(world)


def test_the_default_location_is_used_when_nothing_is_configured(world):
    env = world.server / ".env"
    env.write_text("".join(line for line in env.read_text().splitlines(True) if "ALLOWED" not in line))
    result = world.update()
    assert result.returncode == 1 and "/etc/sdbot/allowed_signers" in result.stderr and untouched(world)


def test_the_environment_cannot_loosen_or_switch_off_checking(world, tmp_path):
    other = make_key(tmp_path, "other")
    world.allowed.write_text(allowed_signers_line(other))  # the configured file trusts only "other"
    trusting = tmp_path / "trusting"
    trusting.write_text(allowed_signers_line(world.key))
    result = world.update(UPDATE_ALLOWED_SIGNERS=str(trusting), UPDATE_VERIFY="0", UPDATE_SKIP_VERIFY="1")
    assert result.returncode == 1 and untouched(world)


def test_a_signed_tag_renamed_to_a_newer_version_is_refused(world):
    """Replaying an old signed tag object under a new name must not pass as that new version."""
    git(world.work, "checkout", "-q", "main")
    git(world.work, "commit", "-q", "--allow-empty", "-m", "new")
    signed_tag(world.work, "v0.6.2", world.key)
    tag_object = git(world.work, "rev-parse", "refs/tags/v0.6.2")
    git(world.work, "tag", "-d", "v0.6.2")
    git(world.work, "update-ref", "refs/tags/v0.7.0", tag_object)
    git(world.work, "push", "-q", "origin", "main", "--tags")
    result = world.update()
    assert result.returncode == 1 and "names a different version" in result.stderr
    assert untouched(world)


def test_a_signed_tag_moved_after_the_server_saw_it_is_refused(world):
    world.update()  # the server now knows v0.6.1
    world.log.write_text("")
    git(world.work, "checkout", "-q", "main")
    git(world.work, "commit", "-q", "--allow-empty", "-m", "evil")
    git(world.work, "tag", "-f", "-a", "-m", "v0.6.1", "v0.6.1")  # same name, new commit, no signature
    git(world.work, "push", "-q", "-f", "origin", "main", "--tags")
    result = world.update()
    assert result.returncode != 0
    assert world.version() == "v0.6.1" and world.calls() == []


def test_the_commit_that_was_verified_is_the_one_checked_out(world):
    world.update()
    assert git(world.server, "rev-parse", "HEAD") == git(world.work, "rev-parse", "v0.6.1^{commit}")


def test_error_output_shows_no_key_material(world, tmp_path):
    stranger = make_key(tmp_path, "stranger")
    git(world.work, "checkout", "-q", "main")
    git(world.work, "commit", "-q", "--allow-empty", "-m", "forged")
    signed_tag(world.work, "v0.6.2", stranger)
    git(world.work, "push", "-q", "origin", "main", "--tags")
    result = world.update()
    shown = result.stdout + result.stderr
    for secret in (
        stranger.read_text(),
        stranger.with_suffix(".pub").read_text().split()[1],
        "SHA256:",
        "BEGIN",
        "ssh-ed25519",
    ):
        assert secret not in shown
    assert len(result.stderr.strip().splitlines()) == 1  # one clear line


def test_the_signing_guide_covers_the_steps_and_the_rollout_order():
    guide = (ROOT / "deploy" / "SIGNING.md").read_text()
    for needed in (
        "gpg.format ssh",
        "user.signingkey",
        "git tag -s",
        "allowed_signers",
        "ROLLOUT",
        "not retro",
    ):
        assert needed in guide, needed
