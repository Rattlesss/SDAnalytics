"""The slash commands (/report, /set-report-channel, /backfill) and bot plumbing, without Discord."""

from __future__ import annotations

from contextlib import asynccontextmanager
from types import SimpleNamespace

import discord
import pytest
from discord import app_commands

from feedback_pipeline.bot import maintenance as mt
from feedback_pipeline.bot import report_panel as rp
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.__main__ import FeedbackBot, register_commands, require_env


class _Response:
    def __init__(self):
        self.sent, self.deferred, self.done = [], False, False

    def is_done(self):
        return self.done

    async def send_message(self, *args, **kwargs):
        self.done = True
        self.sent.append((args, kwargs))

    async def defer(self, **kwargs):
        self.done = True
        self.deferred = True


class _Interaction:
    def __init__(self, user_id=1):
        self.user = SimpleNamespace(id=user_id)
        self.response = _Response()
        self.followups = []
        self.followup = SimpleNamespace(send=self._followup)

    async def _followup(self, *args, **kwargs):
        self.followups.append((args, kwargs))


class _Pool:
    def __init__(self, conn):
        self.conn = conn

    def connection(self):
        @asynccontextmanager
        async def _cm():
            yield self.conn

        return _cm()


@pytest.fixture
def bot(aconn):
    bot = FeedbackBot(database_url="postgresql://unused", guild_id=1)
    bot.pool = _Pool(aconn)
    register_commands(bot)
    return bot


def _command(bot, name):
    return bot.tree.get_command(name).callback


def _perms(**overrides):
    values = {"view_channel": True, "send_messages": True, "embed_links": True, "attach_files": True}
    values.update(overrides)
    return SimpleNamespace(**values)


class _TextChannel:
    mention = "#staff"

    def __init__(self, channel_id=50, mine=None, everyone=None):
        self.id = channel_id
        self.guild = SimpleNamespace(me="me", default_role="everyone")
        self._perms = {"me": mine or _perms(), "everyone": everyone or _perms(view_channel=False)}
        self.sent = []

    def permissions_for(self, who):
        return self._perms[who]

    async def send(self, **kwargs):
        self.sent.append(kwargs)
        return SimpleNamespace(id=900 + len(self.sent), channel=self)


# --- /report ------------------------------------------------------------------------------


async def test_report_opens_a_private_panel(bot):
    interaction = _Interaction(user_id=7)
    await _command(bot, "report")(interaction)
    ((_args, kwargs),) = interaction.response.sent
    assert kwargs["ephemeral"] is True and isinstance(kwargs["view"], rp.ReportPanel)
    assert bot.report_panels[7] is kwargs["view"]
    kwargs["view"].timer.cancel()


async def test_running_report_again_resumes_the_draft_and_retires_the_old_panel(bot):
    first = _Interaction(user_id=7)
    await _command(bot, "report")(first)
    old = first.response.sent[0][1]["view"]
    old.draft.kind, old.draft.title = "bug", "half written"

    second = _Interaction(user_id=7)
    await _command(bot, "report")(second)
    new = second.response.sent[0][1]["view"]
    assert new is not old and new.draft.title == "half written" and new.draft.kind == "bug"
    assert old.state == "replaced" and bot.report_panels[7] is new
    new.timer.cancel()


async def test_resumed_screenshot_is_attached_again(bot):
    first = _Interaction(user_id=7)
    await _command(bot, "report")(first)
    old = first.response.sent[0][1]["view"]
    old.draft.kind, old.draft.screenshot = "bug", (b"\x89PNG", "image/png")
    second = _Interaction(user_id=7)
    await _command(bot, "report")(second)
    new = second.response.sent[0][1]["view"]
    assert second.response.sent[0][1]["files"][0].filename == "screenshot.png"
    new.timer.cancel()


async def test_two_people_have_separate_drafts(bot):
    for user in (1, 2):
        await _command(bot, "report")(_Interaction(user_id=user))
    assert bot.report_panels[1] is not bot.report_panels[2]
    for panel in bot.report_panels.values():
        panel.timer.cancel()


# --- /set-report-channel -----------------------------------------------------------------


async def test_set_report_channel_saves_it(bot, aconn):
    interaction, channel = _Interaction(), _TextChannel(channel_id=50)
    await _command(bot, "set-report-channel")(interaction, channel)
    assert await repo.get_report_channel(aconn) == 50
    assert "Report cards will be posted in #staff" in interaction.response.sent[0][0][0]
    assert "Warning" not in interaction.response.sent[0][0][0]


async def test_set_report_channel_warns_when_everyone_can_see_it(bot):
    interaction = _Interaction()
    await _command(bot, "set-report-channel")(interaction, _TextChannel(everyone=_perms()))
    assert "everyone in the server can see that channel" in interaction.response.sent[0][0][0]


async def test_set_report_channel_names_missing_permissions_and_saves_nothing(bot, aconn):
    interaction = _Interaction()
    channel = _TextChannel(mine=_perms(embed_links=False, attach_files=False))
    await _command(bot, "set-report-channel")(interaction, channel)
    assert "Embed Links, Attach Files" in interaction.response.sent[0][0][0]
    assert await repo.get_report_channel(aconn) is None


# --- /backfill ----------------------------------------------------------------------------


async def test_backfill_without_a_channel_says_what_to_do(bot):
    interaction = _Interaction()
    await _command(bot, "backfill")(interaction)
    assert interaction.response.deferred
    assert "Run /set-report-channel first" in interaction.followups[0][0][0]


async def test_backfill_posts_cards_and_reports_what_is_left(bot, aconn, monkeypatch):
    for n in range(3):
        await repo.create_report(aconn, 1, repo.NewReport(title=f"t{n}", description="d", bug_type_id=1))
    channel = _TextChannel(channel_id=60)
    await repo.set_report_channel(aconn, 60)
    bot.get_channel = lambda channel_id: channel
    real_backfill = bot.backfill
    monkeypatch.setattr(bot, "backfill", lambda channel: real_backfill(channel, limit=2))

    first = _Interaction()
    await _command(bot, "backfill")(first)
    message = first.followups[0][0][0]
    assert "Posted 2 missing report card(s)" in message and "1 still to go" in message

    second = _Interaction()
    await _command(bot, "backfill")(second)
    assert "Posted 1" in second.followups[0][0][0] and "still to go" not in second.followups[0][0][0]


async def test_backfill_card_for_a_suggestion_with_a_screenshot_link(bot, aconn):
    report_id = await repo.create_report(
        aconn, 1, repo.NewReport(title="old", description="d", bug_type_id=1)
    )
    await repo.add_attachment(aconn, report_id, 77, 88, "bug.png", "image/png", 10)
    channel = _TextChannel(channel_id=61)
    assert await bot.backfill(channel) == (1, 0)
    fields = {f.name: f.value for f in channel.sent[0]["embed"].fields}
    assert fields["Screenshot"].endswith("/channels/1/77/88)")


async def test_backfill_skips_a_card_posted_in_the_meantime(bot, aconn):
    report_id = await repo.create_report(aconn, 1, repo.NewReport(title="t", description="d", bug_type_id=1))
    channel = _TextChannel(channel_id=62)

    real = repo.reports_missing_card

    async def stale(conn, channel_id):
        found = await real(conn, channel_id)
        await repo.add_report_card(conn, report_id, channel_id, 1)  # someone else posted it
        return found

    repo.reports_missing_card, original = stale, repo.reports_missing_card
    try:
        assert await bot.backfill(channel) == (0, 0)
    finally:
        repo.reports_missing_card = original
    assert channel.sent == []


# --- plumbing --------------------------------------------------------------------------------


async def test_error_handler_hides_details_from_the_user(bot):
    interaction = _Interaction()
    await bot.tree.on_error(interaction, app_commands.AppCommandError("secret internals"))
    text = interaction.response.sent[0][0][0]
    assert "went wrong" in text and "secret internals" not in text


async def test_error_handler_uses_followup_once_the_reply_was_sent(bot):
    interaction = _Interaction()
    interaction.response.done = True
    await bot.tree.on_error(interaction, app_commands.AppCommandError("x"))
    assert interaction.followups and not interaction.response.sent


async def test_report_channel_is_looked_up_and_missing_one_is_none(bot, aconn):
    assert await bot.report_channel() is None
    await repo.set_report_channel(aconn, 123)
    found = _TextChannel(channel_id=123)
    bot.get_channel = lambda channel_id: found if channel_id == 123 else None
    assert await bot.report_channel() is found


async def test_reference_data_reloads_from_the_database(bot):
    await bot.reload_reference_data()
    assert len(bot.ref.systems) == 14


async def test_failed_refresh_keeps_the_old_reference_data(bot, monkeypatch):
    await bot.reload_reference_data()
    before = bot.ref

    async def broken():
        raise RuntimeError("database down")

    monkeypatch.setattr(bot, "reload_reference_data", broken)
    await bot.refresh_reference_data.coro(bot)
    assert bot.ref is before


def test_require_env(monkeypatch):
    monkeypatch.setenv("SOME_SETTING", "  value ")
    assert require_env("SOME_SETTING") == "value"
    monkeypatch.setenv("SOME_SETTING", "  ")
    with pytest.raises(SystemExit):
        require_env("SOME_SETTING")
    monkeypatch.delenv("SOME_SETTING")
    with pytest.raises(SystemExit):
        require_env("SOME_SETTING")


def test_unused_discord_import_guard():
    assert discord.utils.MISSING is not None


# --- while the bot is being swapped for a new version ----------------------------------------


async def test_new_reports_are_asked_to_wait_while_the_bot_is_updating(bot, bot_state_dir):
    (bot_state_dir / mt.DRAINING).touch()
    interaction = _Interaction(user_id=7)
    await _command(bot, "report")(interaction)
    ((args, kwargs),) = interaction.response.sent
    assert args == (mt.UPDATING,) and kwargs == {"ephemeral": True}
    assert 7 not in bot.report_panels  # no draft was started, so nothing can be lost


async def test_someone_already_writing_a_report_can_carry_on_while_it_updates(bot, bot_state_dir):
    first = _Interaction(user_id=7)
    await _command(bot, "report")(first)
    old = first.response.sent[0][1]["view"]
    (bot_state_dir / mt.DRAINING).touch()
    second = _Interaction(user_id=7)
    await _command(bot, "report")(second)
    new = second.response.sent[0][1]["view"]
    assert isinstance(new, rp.ReportPanel) and old.state == "replaced"
    new.timer.cancel()


async def test_reports_work_again_once_the_update_flag_is_gone(bot, bot_state_dir):
    flag = bot_state_dir / mt.DRAINING
    flag.touch()
    await _command(bot, "report")(_Interaction(user_id=7))
    flag.unlink()
    again = _Interaction(user_id=7)
    await _command(bot, "report")(again)
    view = again.response.sent[0][1]["view"]
    assert isinstance(view, rp.ReportPanel)
    view.timer.cancel()


# --- the cap on open drafts ------------------------------------------------------------------


async def _open(bot, user):
    interaction = _Interaction(user_id=user)
    await _command(bot, "report")(interaction)
    return interaction.response.sent[0]


async def _fill_up(bot):
    for user in range(1, mt.MAX_OPEN_DRAFTS + 1):
        await _open(bot, user)


def _stop_timers(bot):
    for panel in bot.report_panels.values():
        panel.timer.cancel()


def test_the_cap_is_ten_and_the_busy_text_gives_no_reason():
    assert mt.MAX_OPEN_DRAFTS == 10
    assert mt.BUSY == "The bot is busy right now. Please try again in a few minutes."


async def test_the_eleventh_person_is_told_the_bot_is_busy(bot):
    await _fill_up(bot)
    args, kwargs = await _open(bot, 99)
    assert args == (mt.BUSY,) and kwargs == {"ephemeral": True}
    assert 99 not in bot.report_panels and len(bot.report_panels) == 10
    _stop_timers(bot)


async def test_someone_with_a_panel_can_replace_it_when_the_bot_is_full(bot):
    await _fill_up(bot)
    _args, kwargs = await _open(bot, 3)
    assert isinstance(kwargs["view"], rp.ReportPanel) and len(bot.report_panels) == 10
    _stop_timers(bot)


async def test_a_freed_slot_lets_the_next_person_in_and_the_refused_one_can_retry(bot):
    await _fill_up(bot)
    await _open(bot, 99)  # refused
    bot.report_panels[4].discard()  # cancel, submit and expire all end in _finish like this
    _args, kwargs = await _open(bot, 99)
    assert isinstance(kwargs["view"], rp.ReportPanel) and len(bot.report_panels) == 10
    _stop_timers(bot)


async def test_expiring_frees_a_slot(bot):
    await _fill_up(bot)
    bot.report_panels[2].last_interaction = None  # the fake has no token to edit
    await bot.report_panels[2].expire()
    assert len(bot.report_panels) == 9
    _args, kwargs = await _open(bot, 99)
    assert isinstance(kwargs["view"], rp.ReportPanel)
    _stop_timers(bot)


async def test_the_updating_message_still_wins_over_busy_while_draining(bot, bot_state_dir):
    await _fill_up(bot)
    (bot_state_dir / mt.DRAINING).touch()
    args, _kwargs = await _open(bot, 99)
    assert args == (mt.UPDATING,)
    _stop_timers(bot)
