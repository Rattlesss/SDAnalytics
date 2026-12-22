"""The two small tables behind the changelog posts: where they go, and what each channel already has."""

from __future__ import annotations

import psycopg
import pytest

from feedback_pipeline.bot import repository as repo


async def test_nothing_is_set_up_at_first(aconn):
    assert await repo.get_changelog_channel(aconn) is None
    assert await repo.posted_versions(aconn, 5) == set()


async def test_setting_the_channel_remembers_where_and_from_which_version(aconn):
    await repo.set_changelog_channel(aconn, 5, "0.6.9")
    assert await repo.get_changelog_channel(aconn) == repo.ChangelogChannel(5, "0.6.9")


async def test_choosing_the_same_channel_again_keeps_its_starting_point(aconn):
    await repo.set_changelog_channel(aconn, 5, "0.6.9")
    await repo.set_changelog_channel(aconn, 5, "0.7.0")
    assert await repo.get_changelog_channel(aconn) == repo.ChangelogChannel(5, "0.6.9")


async def test_moving_to_another_channel_starts_over_from_the_current_version(aconn):
    await repo.set_changelog_channel(aconn, 5, "0.6.9")
    await repo.set_changelog_channel(aconn, 6, "0.7.0")
    assert await repo.get_changelog_channel(aconn) == repo.ChangelogChannel(6, "0.7.0")


async def test_there_is_only_ever_one_changelog_channel(aconn):
    await repo.set_changelog_channel(aconn, 5, "0.6.9")
    await repo.set_changelog_channel(aconn, 6, "0.6.9")
    assert (await (await aconn.execute("SELECT count(*) FROM changelog_channel")).fetchone())[0] == 1


async def test_posts_are_remembered_per_channel(aconn):
    await repo.record_changelog_post(aconn, 5, "0.6.8", 900)
    await repo.record_changelog_post(aconn, 5, "0.6.9", 901)
    await repo.record_changelog_post(aconn, 6, "0.1.0", 902)
    assert await repo.posted_versions(aconn, 5) == {"0.6.8", "0.6.9"}
    assert await repo.posted_versions(aconn, 6) == {"0.1.0"}
    assert await repo.posted_versions(aconn, 7) == set()  # a new channel (or server) has had nothing


async def test_recording_a_post_twice_keeps_one_row_with_the_latest_message(aconn):
    await repo.record_changelog_post(aconn, 5, "0.6.8", 900)
    await repo.record_changelog_post(aconn, 5, "0.6.8", 950)
    rows = await (await aconn.execute("SELECT message_id FROM changelog_posts")).fetchall()
    assert rows == [(950,)]


@pytest.mark.parametrize("bad", ["", "1.2", "v1.2.3", "1.2.3.4", "latest", "1.2.x"])
async def test_the_database_refuses_a_malformed_version(aconn, bad):
    with pytest.raises(psycopg.errors.CheckViolation):
        await repo.record_changelog_post(aconn, 5, bad, 1)


async def test_the_tables_hold_places_and_versions_never_people(aconn):
    async def columns(table):
        cursor = await aconn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = %s ORDER BY 1", (table,)
        )
        return [row[0] for row in await cursor.fetchall()]

    assert await columns("changelog_channel") == ["announce_after", "channel_id", "id", "updated_at"]
    assert await columns("changelog_posts") == ["channel_id", "message_id", "posted_at", "version"]
