"""Denied reports are deleted 72 hours after staff deny them: the report, its screenshot and its cards."""

from __future__ import annotations

import discord
import pytest

from fakes import FakeBot
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot import repository_denied as denied
from feedback_pipeline.bot.denied_purge import DENIED_RETENTION_HOURS, purge_denied

HOURS = DENIED_RETENTION_HOURS


class _Message:
    def __init__(self, bot, channel_id, message_id):
        self.bot, self.key = bot, (channel_id, message_id)

    async def delete(self):
        failure = self.bot.failures.get(self.key)
        if failure:
            raise failure
        self.bot.deleted.append(self.key)


class _Channel:
    def __init__(self, bot, channel_id):
        self.bot, self.channel_id = bot, channel_id

    def get_partial_message(self, message_id):
        return _Message(self.bot, self.channel_id, message_id)


class _Bot(FakeBot):
    def __init__(self, conn):
        super().__init__(conn)
        self.deleted, self.failures = [], {}

    def get_partial_messageable(self, channel_id):
        return _Channel(self, channel_id)


def _http(kind, status):
    response = type("Response", (), {"status": status, "reason": "x"})()
    return kind(response, "x")


async def _report(conn, uid=4242, title="junk", card=(10, 77), screenshot=False):
    report_id = await repo.create_report(
        conn, uid, repo.NewReport(title=title, description="d", bug_type_id=1, system_id=1)
    )
    if card:
        await repo.add_report_card(conn, report_id, *card)
    if screenshot:
        await repo.add_attachment(conn, report_id, *card, "bug-1.png", "image/png", 10)
    return report_id


async def _deny(conn, report_id, hours_ago):
    """Deny a report `hours_ago` hours ago. Moving the clock back takes more rights than the bot has."""
    await conn.execute("UPDATE reports SET status = 'invalid' WHERE id = %s", (report_id,))
    await conn.execute("RESET ROLE")
    await conn.execute(
        "UPDATE reports SET resolved_at = now() - make_interval(hours => %s) WHERE id = %s",
        (hours_ago, report_id),
    )
    await conn.execute("SET ROLE bot_rw")


async def _exists(conn, report_id):
    return (
        await (await conn.execute("SELECT count(*) FROM reports WHERE id = %s", (report_id,))).fetchone()
    )[0] == 1


def test_the_window_is_72_hours():
    assert HOURS == 72


# --- what is due ------------------------------------------------------------------------------


async def test_only_reports_denied_more_than_72_hours_ago_are_due(aconn):
    old = await _report(aconn, title="old denial", card=(10, 1))
    recent = await _report(aconn, title="recent denial", card=(10, 2))
    pending = await _report(aconn, title="pending", card=(10, 3))
    approved = await _report(aconn, title="approved", card=(10, 4))
    await _deny(aconn, old, HOURS + 1)
    await _deny(aconn, recent, HOURS - 1)
    await aconn.execute("UPDATE reports SET status = 'triaged' WHERE id = %s", (approved,))
    assert [d.report_id for d in await denied.denied_due(aconn, HOURS, 50)] == [old]
    assert pending not in [d.report_id for d in await denied.denied_due(aconn, HOURS, 50)]


async def test_a_denial_that_was_undone_is_not_due(aconn):
    report_id = await _report(aconn)
    await _deny(aconn, report_id, HOURS + 5)
    await aconn.execute("UPDATE reports SET status = 'new' WHERE id = %s", (report_id,))  # Undo
    assert await denied.denied_due(aconn, HOURS, 50) == []


async def test_a_due_report_lists_its_card_and_its_screenshot_message_once_each(aconn):
    report_id = await _report(aconn, card=(10, 77), screenshot=True)  # the screenshot IS the card's message
    await repo.add_report_card(aconn, report_id, 11, 88)  # and a card in a second channel
    await _deny(aconn, report_id, HOURS + 1)
    (due,) = await denied.denied_due(aconn, HOURS, 50)
    assert sorted(due.messages) == [(10, 77), (11, 88)]


async def test_a_batch_is_limited_and_oldest_first(aconn):
    ids = [await _report(aconn, card=(10, n)) for n in range(1, 4)]
    for report_id in ids:
        await _deny(aconn, report_id, HOURS + 1)
    assert [d.report_id for d in await denied.denied_due(aconn, HOURS, 2)] == ids[:2]


# --- deleting them ----------------------------------------------------------------------------


async def test_deleting_removes_the_report_its_screenshot_its_card_and_an_unused_reporter(aconn):
    report_id = await _report(aconn, uid=9001, screenshot=True)
    await _deny(aconn, report_id, HOURS + 1)
    assert await denied.delete_denied(aconn, [report_id], HOURS) == 1
    assert not await _exists(aconn, report_id)
    for table in ("attachments", "report_cards"):
        count = (
            await (
                await aconn.execute(f"SELECT count(*) FROM {table} WHERE report_id = %s", (report_id,))
            ).fetchone()
        )[0]
        assert count == 0
    left = (
        await (await aconn.execute("SELECT count(*) FROM reporters WHERE discord_uid = 9001")).fetchone()
    )[0]
    assert left == 0


async def test_a_reporter_with_another_report_is_kept(aconn):
    denied_id = await _report(aconn, uid=9001, card=(10, 1))
    kept_id = await _report(aconn, uid=9001, card=(10, 2))
    await _deny(aconn, denied_id, HOURS + 1)
    await denied.delete_denied(aconn, [denied_id], HOURS)
    assert await _exists(aconn, kept_id)
    left = (
        await (await aconn.execute("SELECT count(*) FROM reporters WHERE discord_uid = 9001")).fetchone()
    )[0]
    assert left == 1


async def test_the_database_refuses_to_delete_anything_that_is_not_an_old_denial(aconn):
    pending = await _report(aconn, card=(10, 1))
    recent = await _report(aconn, card=(10, 2))
    approved = await _report(aconn, card=(10, 3))
    await _deny(aconn, recent, HOURS - 1)
    await aconn.execute("UPDATE reports SET status = 'triaged' WHERE id = %s", (approved,))
    assert await denied.delete_denied(aconn, [pending, recent, approved], HOURS) == 0
    assert all([await _exists(aconn, i) for i in (pending, recent, approved)])


async def test_a_denied_report_that_another_report_points_to_as_its_original_is_kept(aconn):
    original = await _report(aconn, card=(10, 1))
    copy = await _report(aconn, card=(10, 2))
    await _deny(aconn, original, HOURS + 1)
    await aconn.execute("RESET ROLE")
    await aconn.execute(
        "UPDATE reports SET status = 'duplicate', duplicate_of = %s WHERE id = %s", (original, copy)
    )
    await aconn.execute("SET ROLE bot_rw")
    assert await denied.delete_denied(aconn, [original], HOURS) == 0
    assert await _exists(aconn, original)


# --- the purge itself -------------------------------------------------------------------------


async def test_purging_deletes_the_discord_messages_and_then_the_report(aconn):
    bot = _Bot(aconn)
    report_id = await _report(aconn, screenshot=True, card=(10, 77))
    await _deny(aconn, report_id, HOURS + 1)
    assert await purge_denied(bot) == 1
    assert bot.deleted == [(10, 77)]
    assert not await _exists(aconn, report_id)


async def test_a_message_that_is_already_gone_does_not_stop_the_purge(aconn):
    bot = _Bot(aconn)
    bot.failures[(10, 77)] = _http(discord.NotFound, 404)
    report_id = await _report(aconn, card=(10, 77))
    await _deny(aconn, report_id, HOURS + 1)
    assert await purge_denied(bot) == 1
    assert not await _exists(aconn, report_id)


async def test_a_message_that_cannot_be_deleted_keeps_its_report_for_the_next_try(aconn):
    bot = _Bot(aconn)
    bot.failures[(10, 1)] = _http(discord.Forbidden, 403)
    stuck = await _report(aconn, title="stuck", card=(10, 1))
    fine = await _report(aconn, title="fine", card=(10, 2))
    for report_id in (stuck, fine):
        await _deny(aconn, report_id, HOURS + 1)
    assert await purge_denied(bot) == 1
    assert await _exists(aconn, stuck) and not await _exists(aconn, fine)
    del bot.failures[(10, 1)]
    assert await purge_denied(bot) == 1  # the next run finishes the job
    assert not await _exists(aconn, stuck)


async def test_a_report_with_no_card_is_deleted_straight_away(aconn):
    bot = _Bot(aconn)
    report_id = await _report(aconn, card=None)
    await _deny(aconn, report_id, HOURS + 1)
    assert await purge_denied(bot) == 1
    assert bot.deleted == [] and not await _exists(aconn, report_id)


async def test_with_nothing_due_nothing_happens(aconn):
    bot = _Bot(aconn)
    report_id = await _report(aconn)
    assert await purge_denied(bot) == 0
    assert bot.deleted == [] and await _exists(aconn, report_id)


@pytest.mark.parametrize("bad", [discord.HTTPException])
async def test_a_server_error_from_discord_also_keeps_the_report(aconn, bad):
    bot = _Bot(aconn)
    bot.failures[(10, 77)] = _http(bad, 500)
    report_id = await _report(aconn, card=(10, 77))
    await _deny(aconn, report_id, HOURS + 1)
    assert await purge_denied(bot) == 0
    assert await _exists(aconn, report_id)


async def test_one_run_handles_a_limited_batch_and_the_next_run_does_the_rest(aconn, monkeypatch):
    from feedback_pipeline.bot import denied_purge

    monkeypatch.setattr(denied_purge, "BATCH", 2)
    bot = _Bot(aconn)
    ids = [await _report(aconn, card=(10, n)) for n in range(1, 4)]
    for report_id in ids:
        await _deny(aconn, report_id, HOURS + 1)
    assert await purge_denied(bot) == 2
    assert await purge_denied(bot) == 1


async def test_a_failed_delete_is_logged_without_saying_which_report_or_message(aconn, caplog):
    bot = _Bot(aconn)
    bot.failures[(10, 77)] = _http(discord.Forbidden, 403)
    report_id = await _report(aconn, uid=555666777, card=(10, 77))
    await _deny(aconn, report_id, HOURS + 1)
    with caplog.at_level("WARNING", logger="feedback_bot"):
        await purge_denied(bot)
    (record,) = caplog.records
    assert (
        record.getMessage()
        == "a denied report's Discord message could not be deleted; it will be tried again"
    )
    for secret in ("555666777", "77", str(report_id)):
        assert secret not in record.getMessage()
