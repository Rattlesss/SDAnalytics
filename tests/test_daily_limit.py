"""At most five reports per person in 24 hours, counted from the saved reports. Staff are exempt."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import discord

from fakes import FakeBot, FakeInteraction, as_admin, make_ref
from feedback_pipeline.bot import report_draft as rd
from feedback_pipeline.bot import report_panel as rp
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.access import is_staff

UID = 4242


async def _save(conn, uid=UID, hours_ago=0.0):
    report_id = await repo.create_report(conn, uid, repo.NewReport(title="t", description="d", bug_type_id=1))
    async with as_admin(conn):
        await conn.execute(
            "UPDATE reports SET created_at = now() - make_interval(secs => %s) WHERE id = %s",
            (hours_ago * 3600, report_id),
        )
    return report_id


def test_the_limit_is_five_a_day():
    assert (rd.DAILY_LIMIT, rd.DAILY_WINDOW_HOURS) == (5, 24)


# --- the count ---------------------------------------------------------------------------------


async def test_under_the_limit_nothing_blocks(aconn):
    for _ in range(4):
        await _save(aconn)
    assert await repo.daily_limit_until(aconn, UID, 5, 24) is None


async def test_at_the_limit_it_says_when_the_oldest_of_the_five_ages_out(aconn):
    for hours_ago in (0, 1, 2, 3, 10):  # the fifth-newest is ten hours old
        await _save(aconn, hours_ago=hours_ago)
    until = await repo.daily_limit_until(aconn, UID, 5, 24)
    expected = datetime.now(UTC) + timedelta(hours=14)
    assert until is not None and abs((until - expected).total_seconds()) < 60


async def test_reports_older_than_a_day_and_other_people_do_not_count(aconn):
    for _ in range(4):
        await _save(aconn)
    await _save(aconn, hours_ago=25)  # too old
    for _ in range(3):
        await _save(aconn, uid=999)  # someone else
    assert await repo.daily_limit_until(aconn, UID, 5, 24) is None
    await _save(aconn)  # the fifth recent one
    assert await repo.daily_limit_until(aconn, UID, 5, 24) is not None


async def test_the_count_forgets_a_person_who_deleted_their_data(aconn):
    for _ in range(5):
        await _save(aconn)
    await repo.forget_reporter(aconn, UID)
    assert await repo.daily_limit_until(aconn, UID, 5, 24) is None


# --- submitting --------------------------------------------------------------------------------


async def _real_bug(conn):
    """A report that can really be saved: its answers must be real rows of the reference tables."""
    ref = await repo.load_reference_data(conn)
    return rd.ReportDraft(
        kind="bug",
        title="Car explodes",
        description="It explodes",
        answers={
            "bug_type_id": ref.bug_types[0].id,
            "system_id": ref.systems[0].id,
            "platform_id": None,
            "version_id": ref.versions[0].id,
            "used_mods": 0,
        },
    )


def _text(interaction):
    return str(interaction.edits[-1]["view"].to_components())


async def test_the_sixth_report_in_a_day_is_held_back_and_the_draft_is_kept(aconn):
    for _ in range(5):
        await _save(aconn)
    bot = FakeBot(aconn, make_ref())
    panel = rp.ReportPanel(bot, user_id=UID, draft=await _real_bug(aconn))
    click = FakeInteraction()
    await panel._submit(click)
    assert bot.channel.sent == [] and panel.state == "active" and panel.draft.title == "Car explodes"
    assert "limit of 5 reports in 24 hours" in _text(click) and "<t:" in _text(click)
    assert "Your draft is kept" in _text(click)
    panel.timer.cancel()


async def test_the_fifth_report_is_still_allowed(aconn):
    for _ in range(4):
        await _save(aconn)
    bot = FakeBot(aconn, make_ref())
    panel = rp.ReportPanel(bot, user_id=UID, draft=await _real_bug(aconn))
    await panel._submit(FakeInteraction())
    assert panel.state == "submitted" and len(bot.channel.sent) == 1


async def test_staff_are_not_limited(aconn):
    for _ in range(7):
        await _save(aconn)
    bot = FakeBot(aconn, make_ref())
    panel = rp.ReportPanel(bot, user_id=UID, draft=await _real_bug(aconn))
    panel.is_staff = True
    await panel._submit(FakeInteraction())
    assert panel.state == "submitted"


async def test_a_new_panel_is_not_staff_until_the_opener_says_so(aconn):
    assert rp.ReportPanel(FakeBot(aconn, make_ref()), user_id=1).is_staff is False


async def test_if_the_count_cannot_be_read_the_report_still_goes_through(aconn, monkeypatch):
    async def broken(*args):
        raise RuntimeError("database hiccup")

    monkeypatch.setattr(rp.repo, "daily_limit_until", broken)
    bot = FakeBot(aconn, make_ref())
    panel = rp.ReportPanel(bot, user_id=UID, draft=await _real_bug(aconn))
    await panel._submit(FakeInteraction())
    assert panel.state == "submitted"  # a broken spam check must not stop a real report


# --- who counts as staff -----------------------------------------------------------------------


def test_staff_means_ban_members_and_nobody_else():
    def user(**perms):
        return SimpleNamespace(guild_permissions=discord.Permissions(**perms))

    assert is_staff(user(ban_members=True)) is True
    assert is_staff(user(manage_guild=True, kick_members=True)) is False
    assert is_staff(SimpleNamespace()) is False  # no server permissions at all
