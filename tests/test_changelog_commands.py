"""/set-changelog-channel and /backfill-changelog."""

from __future__ import annotations

from types import SimpleNamespace

from changelog_world import (  # noqa: F401
    Channel,
    FeedbackBot,
    Interaction,
    choose,
    entry_text,
    refusal,
    run,
    sent_versions,
    use,
)
from feedback_pipeline.bot import announce
from feedback_pipeline.bot import changelog as cl
from feedback_pipeline.bot import repository as repo

# --- /set-changelog-channel --------------------------------------------------------------------------


async def test_choosing_the_channel_saves_it_from_the_current_version(bot, aconn, releases):
    releases("0.6.8", "0.6.9")
    interaction, channel = Interaction(), Channel()
    await run(bot, "set-changelog-channel", interaction, channel)
    assert await repo.get_changelog_channel(aconn) == repo.ChangelogChannel(70, "0.6.9")
    assert (
        "#notes70" in interaction.response.sent[0] and "/backfill-changelog" in interaction.response.sent[0]
    )


async def test_a_channel_it_cannot_post_in_is_refused_naming_what_is_missing(bot, aconn, releases):
    releases("0.6.9")
    interaction, channel = Interaction(), Channel()
    channel.allowed = SimpleNamespace(view_channel=True, send_messages=False)
    await run(bot, "set-changelog-channel", interaction, channel)
    assert (
        "Send Messages" in interaction.response.sent[0] and "View Channel" not in interaction.response.sent[0]
    )
    assert await repo.get_changelog_channel(aconn) is None


async def test_it_will_not_set_up_when_the_changelog_cannot_be_read(bot, aconn, tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "CHANGELOG_PATH", tmp_path / "missing.md")
    interaction = Interaction()
    await run(bot, "set-changelog-channel", interaction, Channel())
    assert "changelog" in interaction.response.sent[0].lower()
    assert await repo.get_changelog_channel(aconn) is None


async def test_both_commands_are_for_server_managers_in_a_server_only(bot):
    for name in ("set-changelog-channel", "backfill-changelog"):
        command = bot.tree.get_command(name)
        assert command.default_permissions.manage_guild is True and command.guild_only is True


# --- /backfill-changelog ---------------------------------------------------------------------------------


async def test_backfill_needs_a_channel_first(bot, releases):
    releases("0.6.9")
    interaction = Interaction()
    await run(bot, "backfill-changelog", interaction)
    assert interaction.response.deferred and "Run /set-changelog-channel first" in interaction.followups[0]


async def test_backfill_posts_everything_oldest_first_then_has_nothing_left(bot, aconn, releases):
    releases("0.1.0", "0.2.0", "0.3.0")
    channel = Channel()
    await choose(bot, aconn, channel, "0.3.0")
    first = Interaction()
    await run(bot, "backfill-changelog", first)
    assert sent_versions(channel) == ["0.1.0", "0.2.0", "0.3.0"]
    assert "Posted 3" in first.followups[0]
    again = Interaction()
    await run(bot, "backfill-changelog", again)
    assert len(channel.sent) == 3 and "already has every" in again.followups[0]


async def test_preview_lists_what_would_be_posted_and_posts_nothing(bot, aconn, releases):
    releases("0.1.0", "0.2.0")
    channel = Channel()
    await choose(bot, aconn, channel, "0.2.0")
    interaction = Interaction()
    await run(bot, "backfill-changelog", interaction, preview=True)
    message = interaction.followups[0]
    assert message.index("0.1.0") < message.index("0.2.0") and "Nothing was posted" in message
    assert channel.sent == [] and await repo.posted_versions(aconn, channel.id) == set()


async def test_backfill_only_adds_what_the_channel_is_missing(bot, aconn, releases):
    releases("0.1.0", "0.2.0", "0.3.0")
    channel = Channel()
    await choose(bot, aconn, channel, "0.1.0")
    await repo.record_changelog_post(aconn, channel.id, "0.2.0", 5)  # a hand-posted or earlier one
    await run(bot, "backfill-changelog", Interaction())
    assert sent_versions(channel) == ["0.1.0", "0.3.0"]


async def test_backfill_works_in_a_brand_new_channel_after_a_move(bot, aconn, releases):
    releases("0.1.0", "0.2.0")
    old, new = Channel(70), Channel(71)
    await choose(bot, aconn, old, "0.2.0")
    await run(bot, "backfill-changelog", Interaction())
    await run(bot, "set-changelog-channel", Interaction(), new)  # e.g. the bot moved to another server
    use(bot, new)
    await run(bot, "backfill-changelog", Interaction())
    assert sent_versions(old) == sent_versions(new) == ["0.1.0", "0.2.0"]


async def test_a_long_backlog_is_posted_in_batches(bot, aconn, releases, monkeypatch):
    releases(*(f"0.1.{n}" for n in range(5)))
    monkeypatch.setattr(announce, "BACKFILL_LIMIT", 2)
    channel = Channel()
    await choose(bot, aconn, channel, "0.1.4")
    first = Interaction()
    await run(bot, "backfill-changelog", first)
    assert "Posted 2" in first.followups[0] and "3 still to go" in first.followups[0]
    assert sent_versions(channel) == ["0.1.0", "0.1.1"]


async def test_backfill_that_discord_stops_says_how_far_it_got(bot, aconn, releases):
    releases("0.1.0", "0.2.0", "0.3.0")
    channel = Channel(fail_after=1)
    await choose(bot, aconn, channel, "0.3.0")
    interaction = Interaction()
    await run(bot, "backfill-changelog", interaction)
    message = interaction.followups[0]
    assert "Posted 1 of 3" in message and "#notes70" in message and "permissions" in message
    assert await repo.posted_versions(aconn, channel.id) == {"0.1.0"}


async def test_backfill_with_an_unreadable_changelog_says_so(bot, aconn, tmp_path, monkeypatch):
    channel = Channel()
    await choose(bot, aconn, channel, "0.1.0")
    monkeypatch.setattr(cl, "CHANGELOG_PATH", tmp_path / "missing.md")
    interaction = Interaction()
    await run(bot, "backfill-changelog", interaction)
    assert "changelog" in interaction.followups[0].lower() and channel.sent == []
