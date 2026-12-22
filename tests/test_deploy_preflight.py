"""deploy/update.sh checks that .env has every setting a release insists on, before it touches anything.

A release's compose file can require a setting with ${NAME:?message}. If .env doesn't have it yet,
deploying would break the stack, so the updater stops first: no backup, no checkout, no swap, and the
release is not marked as failed. Once the setting is added, the next run deploys it.
"""

from __future__ import annotations


def compose_needing(*names):
    lines = "".join(f"      V{n}: ${{{name}:?set {name} in .env}}\n" for n, name in enumerate(names))
    return f"services:\n  bot:\n    environment:\n{lines}"


def add_to_env(world, line):
    with (world.server / ".env").open("a") as env:
        env.write(line + "\n")


def untouched(world):
    return (
        world.version() == "v0.6.0"
        and world.calls() == []
        and not (world.server / ".git" / "sdanalytics-failed").exists()
    )


def test_a_release_needing_a_missing_setting_is_not_deployed_and_nothing_is_touched(world):
    world.release_on_main("v0.6.2", compose_needing("BOT_DB_PASSWORD"))
    result = world.update()
    assert result.returncode == 1
    assert "v0.6.2 needs BOT_DB_PASSWORD in .env" in result.stderr
    assert untouched(world)


def test_the_next_run_deploys_it_once_the_setting_is_added(world):
    world.release_on_main("v0.6.2", compose_needing("BOT_DB_PASSWORD"))
    assert world.update().returncode == 1
    add_to_env(world, "BOT_DB_PASSWORD=abc123")
    assert world.update().returncode == 0
    assert world.version() == "v0.6.2"


def test_a_setting_that_is_there_but_empty_counts_as_missing(world):
    world.release_on_main("v0.6.2", compose_needing("BOT_DB_PASSWORD"))
    add_to_env(world, "BOT_DB_PASSWORD=")
    assert world.update().returncode == 1 and untouched(world)


def test_every_missing_setting_is_named_and_present_ones_are_not(world):
    world.release_on_main("v0.6.2", compose_needing("FIRST_ONE", "POSTGRES_USER", "SECOND_ONE"))
    result = world.update()
    assert "FIRST_ONE" in result.stderr and "SECOND_ONE" in result.stderr
    assert "POSTGRES_USER" not in result.stderr


def test_values_from_env_are_never_printed(world):
    world.release_on_main("v0.6.2", compose_needing("BOT_DB_PASSWORD", "POSTGRES_PASSWORD"))
    add_to_env(world, "POSTGRES_PASSWORD=hunter2hunter2")
    result = world.update()
    assert result.returncode == 1 and "hunter2" not in result.stdout + result.stderr


def test_only_hard_requirements_count(world):
    optional = "services:\n  bot:\n    environment:\n      A: ${NOT_NEEDED:-fallback}\n      B: ${ALSO_NOT}\n"
    world.release_on_main("v0.6.2", optional)
    assert world.update().returncode == 0 and world.version() == "v0.6.2"


def test_a_requirement_in_a_comment_is_ignored(world):
    commented = "services: {}\n# was: ${OLD_SETTING:?set OLD_SETTING in .env}\n    # ${ANOTHER:?x}\n"
    world.release_on_main("v0.6.2", commented)
    assert world.update().returncode == 0 and world.version() == "v0.6.2"


def test_the_check_reads_the_new_release_not_what_is_on_disk(world):
    assert (
        "${" not in (world.server / "docker-compose.prod.yml").read_text()
    )  # the running version needs nothing
    world.release_on_main("v0.6.2", compose_needing("BOT_DB_PASSWORD"))
    assert world.update().returncode == 1
    assert (
        "${" not in (world.server / "docker-compose.prod.yml").read_text()
    )  # and still nothing was checked out


def test_deploy_now_does_not_skip_the_check(world):
    world.release_on_main("v0.6.2", compose_needing("BOT_DB_PASSWORD"))
    assert world.update("--now").returncode == 1 and untouched(world)


def test_a_release_whose_requirements_are_all_met_deploys_as_usual(world):
    world.release_on_main("v0.6.2", compose_needing("POSTGRES_USER", "POSTGRES_PASSWORD"))
    assert world.update().returncode == 0 and world.version() == "v0.6.2"


def test_a_setting_used_in_two_places_is_named_once(world):
    world.release_on_main("v0.6.2", compose_needing("BOT_DB_PASSWORD", "BOT_DB_PASSWORD"))
    assert world.update().stderr.count("BOT_DB_PASSWORD") == 1
