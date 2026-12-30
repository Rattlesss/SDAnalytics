"""The automatic release-note post after an update, and how the bot starts it."""

from __future__ import annotations

import asyncio
import logging

from changelog_world import (  # noqa: F401
    Channel,
    FeedbackBot,
    Interaction,
    choose,
    entry_text,
    logged,
    refusal,
    run,
    sent_versions,
    use,
)
from feedback_pipeline.bot import announce
from feedback_pipeline.bot import changelog as cl
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.card_toggle import CardToggle

# --- the announcer: runs at startup and every 10 minutes ------------------------------------------


async def test_nothing_happens_until_a_channel_is_chosen(bot, releases):
    releases("0.6.9")
    assert await announce.announce_new(bot) == 0


async def test_a_new_version_is_announced_once_and_never_again(bot, aconn, releases):
    releases("0.6.8", "0.6.9")
    channel = Channel()
    await choose(bot, aconn, channel, "0.6.8")
    assert await announce.announce_new(bot) == 1
    assert await announce.announce_new(bot) == 0
    assert sent_versions(channel) == ["0.6.9"]
    assert channel.sent[0][0] == entry_text("0.6.9")  # exactly the entry, nothing added or dropped
    assert await repo.posted_versions(aconn, channel.id) == {"0.6.9"}


async def test_choosing_a_channel_never_dumps_old_notes(bot, aconn, releases):
    releases("0.1.0", "0.2.0", "0.3.0")
    channel = Channel()
    await choose(bot, aconn, channel, "0.3.0")
    assert await announce.announce_new(bot) == 0 and channel.sent == []


async def test_a_rollback_to_an_older_version_posts_nothing(bot, aconn, releases):
    releases("0.1.0", "0.2.0")
    channel = Channel()
    await choose(bot, aconn, channel, "0.3.0")
    assert await announce.announce_new(bot) == 0 and channel.sent == []


async def test_several_releases_at_once_go_out_oldest_first_a_few_at_a_time(bot, aconn, releases):
    releases("0.1.0", *(f"0.2.{n}" for n in range(8)))
    channel = Channel()
    await choose(bot, aconn, channel, "0.1.0")
    assert await announce.announce_new(bot) == announce.MAX_PER_RUN == 5
    assert sent_versions(channel) == [f"0.2.{n}" for n in range(5)]
    assert await announce.announce_new(bot) == 3
    assert sent_versions(channel)[5:] == ["0.2.5", "0.2.6", "0.2.7"]


async def test_a_post_that_discord_refuses_is_not_recorded_and_is_retried_later(bot, aconn, releases, caplog):
    releases("0.6.8", "0.6.9")
    channel = Channel(fail_after=0)
    await choose(bot, aconn, channel, "0.6.8")
    with caplog.at_level(logging.WARNING):
        assert await announce.announce_new(bot) == 0
    assert logged(caplog) == ["changelog post failed (HTTP 403)"]
    assert await repo.posted_versions(aconn, channel.id) == set()
    channel.fail_after = None  # permissions fixed
    assert await announce.announce_new(bot) == 1 and sent_versions(channel) == ["0.6.9"]


async def test_a_failure_part_way_keeps_what_was_sent_and_stops(bot, aconn, releases):
    releases("0.1.0", "0.2.0", "0.3.0", "0.4.0")
    channel = Channel(fail_after=1)
    await choose(bot, aconn, channel, "0.1.0")
    assert await announce.announce_new(bot) == 1
    assert sent_versions(channel) == ["0.2.0"]
    assert await repo.posted_versions(aconn, channel.id) == {"0.2.0"}


async def test_one_refusal_stops_the_run_so_notes_never_go_out_of_order(bot, aconn, releases):
    releases("0.1.0", "0.2.0", "0.3.0")
    channel, calls = Channel(), []
    real_send = channel.send

    async def refuses_once(content, **kwargs):
        calls.append(content)
        if len(calls) == 1:
            raise refusal()
        return await real_send(content, **kwargs)

    channel.send = refuses_once
    await choose(bot, aconn, channel, "0.1.0")
    assert await announce.announce_new(bot) == 0 and len(calls) == 1  # 0.3.0 was never even tried
    assert await announce.announce_new(bot) == 2
    assert sent_versions(channel) == ["0.2.0", "0.3.0"]


async def test_a_channel_missing_from_the_cache_is_fetched_by_its_id(bot, aconn, releases):
    releases("0.6.8", "0.6.9")
    channel, fetched = Channel(), []
    await repo.set_changelog_channel(aconn, channel.id, "0.6.8")
    bot.get_channel = lambda channel_id: None

    async def fetch(channel_id):
        fetched.append(channel_id)
        return channel

    bot.fetch_channel = fetch
    assert await announce.announce_new(bot) == 1 and fetched == [channel.id]


async def test_versions_already_posted_are_skipped_but_the_rest_still_go_out(bot, aconn, releases):
    releases("0.1.0", "0.2.0", "0.3.0")
    channel = Channel()
    await repo.record_changelog_post(aconn, channel.id, "0.1.0", 5)  # e.g. another run got there first
    entries = cl.to_backfill(cl.load_entries(), set())
    assert await announce.post_entries(bot, channel, entries) == 2
    assert sent_versions(channel) == ["0.2.0", "0.3.0"]


async def test_a_deleted_channel_posts_nothing_and_does_not_crash(bot, aconn, releases, caplog):
    releases("0.6.8", "0.6.9")
    await repo.set_changelog_channel(aconn, 70, "0.6.8")
    bot.get_channel = lambda channel_id: None

    async def gone(channel_id):
        raise refusal(404)

    bot.fetch_channel = gone
    with caplog.at_level(logging.WARNING):
        assert await announce.announce_new(bot) == 0
    assert logged(caplog) == ["changelog channel unavailable (HTTP 404)"]


async def test_an_unreadable_changelog_posts_nothing(bot, aconn, tmp_path, monkeypatch):
    channel = Channel()
    await choose(bot, aconn, channel, "0.6.8")
    monkeypatch.setattr(cl, "CHANGELOG_PATH", tmp_path / "missing.md")
    assert await announce.announce_new(bot) == 0 and channel.sent == []


async def test_two_runs_at_the_same_moment_still_post_once(bot, aconn, releases):
    releases("0.6.8", "0.6.9")
    channel = Channel()
    await choose(bot, aconn, channel, "0.6.8")
    results = await asyncio.gather(announce.announce_new(bot), announce.announce_new(bot))
    assert sorted(results) == [0, 1] and sent_versions(channel) == ["0.6.9"]


async def test_notes_can_never_ping_anyone(bot, aconn, releases):
    releases("0.6.8", "0.6.9", line="- tell @everyone and <@123>")
    channel = Channel()
    await choose(bot, aconn, channel, "0.6.8")
    await announce.announce_new(bot)
    assert channel.sent[0][1]["allowed_mentions"].everyone is False
    assert channel.sent[0][1]["allowed_mentions"].users is False


async def test_the_repeating_task_logs_a_failure_and_carries_on(bot, monkeypatch, caplog):
    async def broken(_bot):
        raise RuntimeError("database down")

    monkeypatch.setattr(announce, "announce_new", broken)
    with caplog.at_level(logging.ERROR):
        await FeedbackBot.announce_changelog.coro(bot)
    assert "changelog announcement failed" in caplog.text


# --- wiring ------------------------------------------------------------------------------------------------


async def test_startup_starts_the_announcer_every_ten_minutes_after_the_bot_is_ready(monkeypatch):
    fresh = FeedbackBot(database_url="postgresql://unused", guild_id=1)
    started, waited = [], []

    async def nothing(*args, **kwargs):
        return None

    monkeypatch.setattr(fresh.pool, "open", nothing)
    monkeypatch.setattr(fresh, "reload_reference_data", nothing)
    monkeypatch.setattr(fresh.tree, "sync", nothing)
    monkeypatch.setattr(fresh.refresh_reference_data, "start", lambda: None)
    monkeypatch.setattr(fresh.announce_changelog, "start", lambda: started.append("announcer"))
    await fresh.setup_hook()
    assert started == ["announcer"] and fresh.announce_changelog.minutes == 10
    # Cards posted before a restart keep working: their buttons are looked up by id.
    assert CardToggle in fresh._connection._view_store._dynamic_items.values()

    async def ready():
        waited.append("ready")

    monkeypatch.setattr(fresh, "wait_until_ready", ready)
    await fresh._before_announce_changelog()
    assert waited == ["ready"]  # the first post waits until Discord has connected
