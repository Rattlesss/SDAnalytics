"""/my-data and /forget-me: a person sees and deletes only their own data."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import discord
import pytest

from fakes import FakeInteraction, as_admin, buttons
from feedback_pipeline.bot import privacy_commands as pc
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.__main__ import FeedbackBot, register_commands


class _User(FakeInteraction):
    def __init__(self, user_id):
        super().__init__()
        self.user = SimpleNamespace(id=user_id)


@pytest.fixture
def bot(aconn):
    from fakes import FakePool

    bot = FeedbackBot(database_url="postgresql://unused", guild_id=1)
    bot.pool = FakePool(aconn)
    register_commands(bot)
    return bot


def _command(bot, name):
    return bot.tree.get_command(name).callback


async def _report(aconn, uid, title="t", kind="bug"):
    bug_type = 1 if kind == "bug" else None
    return await repo.create_report(
        aconn, uid, repo.NewReport(title=title, description="d", kind=kind, bug_type_id=bug_type)
    )


async def _reporters(aconn, uid):
    return (
        await (
            await aconn.execute("SELECT count(*) FROM reporters WHERE discord_uid = %s", (uid,))
        ).fetchone()
    )[0]


# --- /my-data -------------------------------------------------------------------------


async def test_my_data_lists_only_my_reports_privately(bot, aconn):
    mine = await _report(aconn, 1, "my crash")
    theirs = await _report(aconn, 2, "someone else's crash")
    interaction = _User(1)
    await _command(bot, "my-data")(interaction)
    ((args, kwargs),) = interaction.messages
    assert kwargs["ephemeral"] is True
    assert "my crash" in args[0] and f"#{mine}" in args[0]
    # Checked by id and title, not by a digit: every line also carries today's date.
    assert "someone else" not in args[0] and f"#{theirs}**" not in args[0]


async def test_my_data_never_pings_anyone(bot, aconn):
    await _report(aconn, 1, "@everyone <@5> hi")
    interaction = _User(1)
    await _command(bot, "my-data")(interaction)
    assert interaction.messages[0][1]["allowed_mentions"].everyone is False


async def test_my_data_says_so_when_nothing_is_stored(bot):
    interaction = _User(99)
    await _command(bot, "my-data")(interaction)
    assert "nothing" in interaction.messages[0][0][0].lower()


async def test_my_data_does_not_show_the_user_id(bot, aconn):
    await _report(aconn, 123456789012345678)
    interaction = _User(123456789012345678)
    await _command(bot, "my-data")(interaction)
    assert "123456789012345678" not in interaction.messages[0][0][0]


async def test_my_data_shows_the_newest_reports_and_says_when_it_trims(bot, aconn):
    for n in range(pc.LIST_LIMIT + 3):
        await _report(aconn, 1, f"report-{n:02d}")
    interaction = _User(1)
    await _command(bot, "my-data")(interaction)
    text = interaction.messages[0][0][0]
    assert f"report-{pc.LIST_LIMIT + 2:02d}" in text and "report-00" not in text
    assert "3 older" in text and len(text) <= 2000


# --- /forget-me -----------------------------------------------------------------------


async def _ask(bot, uid):
    interaction = _User(uid)
    await _command(bot, "forget-me")(interaction)
    ((_args, kwargs),) = interaction.messages
    assert kwargs["ephemeral"] is True
    return kwargs["view"]


async def test_forget_me_asks_first_and_deletes_nothing(bot, aconn):
    await _report(aconn, 1)
    view = await _ask(bot, 1)
    assert set(buttons(view)) == {"Delete my data", "Keep it"}
    assert await _reporters(aconn, 1) == 1


async def test_confirming_removes_the_id_and_keeps_the_report_anonymous(bot, aconn):
    first, second = await _report(aconn, 1, "a"), await _report(aconn, 1, "b", "suggestion")
    other = await _report(aconn, 2, "not mine")
    view = await _ask(bot, 1)
    click = _User(1)
    await buttons(view)["Delete my data"].callback(click)
    assert "2 reports" in str(click.edits[-1]["view"].to_components())
    assert await _reporters(aconn, 1) == 0 and await _reporters(aconn, 2) == 1
    async with as_admin(aconn):
        rows = await (
            await aconn.execute("SELECT id, title, reporter_id FROM reports ORDER BY id")
        ).fetchall()
    assert rows == [(first, "a", None), (second, "b", None), (other, "not mine", rows[2][2])]
    assert rows[2][2] is not None


async def test_declining_keeps_everything(bot, aconn):
    await _report(aconn, 1)
    view = await _ask(bot, 1)
    click = _User(1)
    await buttons(view)["Keep it"].callback(click)
    assert "nothing was deleted" in str(click.edits[-1]["view"].to_components()).lower()
    assert await _reporters(aconn, 1) == 1


async def test_someone_else_cannot_press_my_buttons(bot, aconn):
    await _report(aconn, 1)
    view = await _ask(bot, 1)
    intruder = _User(2)
    assert await view.interaction_check(intruder) is False
    assert await view.interaction_check(_User(1)) is True
    assert await _reporters(aconn, 1) == 1


async def test_forgetting_twice_says_there_was_nothing_left(bot, aconn):
    await _report(aconn, 1)
    view = await _ask(bot, 1)
    await buttons(view)["Delete my data"].callback(_User(1))
    again = _User(1)
    await buttons(view)["Delete my data"].callback(again)
    assert "nothing" in str(again.edits[-1]["view"].to_components()).lower()


async def test_forgetting_with_no_stored_data_deletes_nothing_and_says_so(bot):
    click = _User(5)
    await buttons(await _ask(bot, 5))["Delete my data"].callback(click)
    assert "nothing" in str(click.edits[-1]["view"].to_components()).lower()


async def test_forgetting_also_drops_an_open_draft_and_the_submit_timer(bot, aconn):
    from feedback_pipeline.bot.report_panel import ReportPanel

    await _report(aconn, 1)
    panel = ReportPanel(bot, 1)
    panel.draft.title = "half written"
    bot.report_panels[1] = panel
    bot.last_submit[1] = 123.0
    view = await _ask(bot, 1)
    await buttons(view)["Delete my data"].callback(_User(1))
    assert 1 not in bot.report_panels and 1 not in bot.last_submit
    assert panel.draft.title is None


async def test_after_forgetting_a_new_report_starts_fresh(bot, aconn):
    await _report(aconn, 1, "old")
    await buttons(await _ask(bot, 1))["Delete my data"].callback(_User(1))
    await _report(aconn, 1, "new")
    interaction = _User(1)
    await _command(bot, "my-data")(interaction)
    text = interaction.messages[0][0][0]
    assert "new" in text and "old" not in text


def test_the_confirmation_panel_expires_instead_of_waiting_forever():
    view = pc.ForgetView(bot=SimpleNamespace(), user_id=1)
    assert view.timeout == pc.CONFIRM_SECONDS and isinstance(view, discord.ui.LayoutView)


async def test_the_bot_may_delete_a_reporter_but_still_not_a_report(aconn):
    await _report(aconn, 1)
    await aconn.execute("DELETE FROM reporters WHERE discord_uid = 1")
    with pytest.raises(Exception, match="permission denied"):
        await aconn.execute("DELETE FROM reports")


# --- the exact words, since they are a promise to the person reading them --------------------------------

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


def test_the_done_message_is_exact_for_one_report_and_for_many():
    tail = " Backup copies are gone within 14 days."
    assert (
        pc.done_message(1)
        == "Done. Your Discord user ID is deleted, and 1 report no longer link to you." + tail
    )
    assert (
        pc.done_message(3)
        == "Done. Your Discord user ID is deleted, and 3 reports no longer link to you." + tail
    )
    assert pc.done_message(0).startswith("Done. Your Discord user ID is deleted, and 0 reports")
    assert pc.done_message(None) == pc.NOTHING


def test_the_my_data_message_is_exact():
    reports = [repo.MyReport(7, "suggestion", "a" * 70, "in_progress", NOW)]
    assert pc.my_data_message(reports) == (
        "## Your data\n"
        "Your Discord user ID is stored, and linked to these reports. Staff never see the ID, only the "
        "report. It is deleted 7 days after a report is closed, or 180 days after your latest report. "
        "Use **/forget-me** to delete it now.\n"
        f"**Suggestion #7** · in progress · December 29, 2026 · {'a' * 59}…"
    )


def test_a_title_of_exactly_sixty_characters_is_not_cut():
    line = pc.my_data_message([repo.MyReport(1, "bug", "b" * 60, "new", NOW)]).splitlines()[-1]
    assert line.endswith("b" * 60)


def test_reports_are_one_per_line_and_older_ones_are_counted_only_when_there_are_some():
    exactly = [repo.MyReport(n, "bug", "t", "new", NOW) for n in range(pc.LIST_LIMIT)]
    text = pc.my_data_message(exactly)
    assert len(text.splitlines()) == 2 + pc.LIST_LIMIT and "older" not in text
    assert "…and 1 older." in pc.my_data_message([*exactly, repo.MyReport(99, "bug", "t", "new", NOW)])


def test_the_buttons_are_styled_as_danger_and_as_neutral(bot):
    view = pc.ForgetView(bot, 1)
    styles = {label: b.style for label, b in buttons(view).items()}
    assert styles == {
        "Delete my data": discord.ButtonStyle.danger,
        "Keep it": discord.ButtonStyle.secondary,
    }


def test_every_report_line_is_clean_and_the_question_is_on_the_panel(bot):
    text = pc.my_data_message([repo.MyReport(n, "bug", "t", "new", NOW) for n in range(3)])
    assert text.splitlines()[2:] == [f"**Bug #{n}** · new · December 29, 2026 · t" for n in range(3)]
    assert pc.ForgetView(bot, 1).to_components()[0]["components"][0]["content"] == pc.ASK
