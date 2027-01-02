"""Approve, Deny and Undo on a staff card: who may press them, and what each one does to the report."""

from __future__ import annotations

import re

import discord
import pytest

from fakes import FakeBot, FakeInteraction, card_buttons, card_text
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.access import NOT_STAFF
from feedback_pipeline.bot.card_toggle import CardToggle, card_view
from feedback_pipeline.bot.card_triage import TRIAGE_TEMPLATE, TriageButton

CHANNEL, MESSAGE = 10, 77
REF = repo.ReferenceData(systems=[repo.Option(2, "enemies & ai")])


class _Member:
    def __init__(self, ban_members):
        self.guild_permissions = type("Permissions", (), {"ban_members": ban_members})()


class _Click(FakeInteraction):
    def __init__(self, conn, *, staff=True, message_id=MESSAGE, channel_id=CHANNEL):
        super().__init__()
        self.client = FakeBot(conn)
        self.user = _Member(staff)
        self.message = type("Message", (), {"id": message_id})()
        self.channel_id, self.guild_id = channel_id, 1


async def _saved_card(conn, status="new"):
    report = repo.NewReport(title="Bitten", description="I got bit", bug_type_id=1, system_id=1)
    report_id = await repo.create_report(conn, 4242, report)
    await repo.add_report_card(conn, report_id, CHANNEL, MESSAGE)
    if status != "new":
        await conn.execute("UPDATE reports SET status = %s WHERE id = %s", (status, report_id))
    return report_id


async def _status(conn, report_id):
    return (
        await (await conn.execute("SELECT status::text FROM reports WHERE id = %s", (report_id,))).fetchone()
    )[0]


def _report():
    return repo.NewReport(title="Bitten", description="I got bit", bug_type_id=1, system_id=2)


# --- what a card shows ------------------------------------------------------------------------


def test_a_card_nobody_has_looked_at_offers_approve_and_deny():
    view = card_view(5, _report(), REF)
    assert card_buttons(view) == ["card:open:5", "card:approve:5", "card:deny:5"]
    assert "Awaiting triage" in card_text(view)


@pytest.mark.parametrize(("status", "words"), [("triaged", "Approved"), ("invalid", "Denied")])
def test_a_decided_card_says_so_and_offers_only_undo(status, words):
    view = card_view(5, _report(), REF, status=status)
    assert card_buttons(view) == ["card:open:5", "card:undo:5"]
    assert words in card_text(view) and "Awaiting triage" not in card_text(view)


def test_a_card_in_any_other_state_has_no_triage_buttons():
    view = card_view(5, _report(), REF, status="in_progress")
    assert card_buttons(view) == ["card:open:5"]
    assert "Awaiting triage" not in card_text(view)


def test_the_buttons_are_labeled_for_what_they_do():
    buttons = {act: TriageButton(act, 5).item for act in ("approve", "deny", "undo")}
    assert {act: (b.label, str(b.emoji), b.style) for act, b in buttons.items()} == {
        "approve": ("Approve", "✅", discord.ButtonStyle.success),
        "deny": ("Deny", "⛔", discord.ButtonStyle.danger),
        "undo": ("Undo", "↩️", discord.ButtonStyle.secondary),
    }


def test_the_button_survives_a_restart_because_its_id_says_everything():
    match = re.fullmatch(TRIAGE_TEMPLATE, "card:deny:12")
    assert match and match["act"] == "deny" and match["id"] == "12"
    assert re.fullmatch(TRIAGE_TEMPLATE, "card:open:12") is None
    assert re.fullmatch(TRIAGE_TEMPLATE, "card:deny:12; DROP TABLE reports") is None


async def test_the_id_is_read_back_into_a_working_button():
    match = re.fullmatch(TRIAGE_TEMPLATE, "card:approve:12")
    button = await TriageButton.from_custom_id(None, None, match)
    assert (button.act, button.report_id) == ("approve", 12)


# --- pressing them ----------------------------------------------------------------------------


async def test_approving_marks_the_report_triaged_and_redraws_the_card(aconn):
    report_id = await _saved_card(aconn)
    click = _Click(aconn)
    await TriageButton("approve", report_id).callback(click)
    assert await _status(aconn, report_id) == "triaged"
    (edit,) = click.edits
    assert "Approved" in card_text(edit["view"])
    assert card_buttons(edit["view"]) == [f"card:open:{report_id}", f"card:undo:{report_id}"]


async def test_denying_marks_the_report_invalid(aconn):
    report_id = await _saved_card(aconn)
    click = _Click(aconn)
    await TriageButton("deny", report_id).callback(click)
    assert await _status(aconn, report_id) == "invalid"
    assert "Denied" in card_text(click.edits[0]["view"])


@pytest.mark.parametrize("status", ["triaged", "invalid"])
async def test_undo_puts_a_decided_report_back_in_the_queue(aconn, status):
    report_id = await _saved_card(aconn, status)
    click = _Click(aconn)
    await TriageButton("undo", report_id).callback(click)
    assert await _status(aconn, report_id) == "new"
    assert "Awaiting triage" in card_text(click.edits[0]["view"])


async def test_a_denied_report_can_be_reopened_and_its_closing_time_clears(aconn):
    report_id = await _saved_card(aconn)
    await TriageButton("deny", report_id).callback(_Click(aconn))
    closed = (
        await (await aconn.execute("SELECT resolved_at FROM reports WHERE id = %s", (report_id,))).fetchone()
    )[0]
    assert closed is not None
    await TriageButton("undo", report_id).callback(_Click(aconn))
    reopened = (
        await (await aconn.execute("SELECT resolved_at FROM reports WHERE id = %s", (report_id,))).fetchone()
    )[0]
    assert reopened is None  # the purge clock stops when a decision is undone


async def test_someone_without_ban_members_changes_nothing(aconn):
    report_id = await _saved_card(aconn)
    click = _Click(aconn, staff=False)
    await TriageButton("approve", report_id).callback(click)
    assert await _status(aconn, report_id) == "new"
    assert click.edits == []
    ((args, kwargs),) = click.messages
    assert args[0] == NOT_STAFF and kwargs["ephemeral"]


async def test_the_second_of_two_clicks_does_not_overwrite_the_first(aconn):
    report_id = await _saved_card(aconn, "triaged")  # someone approved it a moment ago
    click = _Click(aconn)
    await TriageButton("deny", report_id).callback(click)
    assert await _status(aconn, report_id) == "triaged"
    assert "Approved" in card_text(click.edits[0]["view"])  # the card catches up to what happened


async def test_a_report_being_worked_on_is_left_alone(aconn):
    report_id = await _saved_card(aconn, "in_progress")
    click = _Click(aconn)
    await TriageButton("deny", report_id).callback(click)
    assert await _status(aconn, report_id) == "in_progress"


async def test_a_button_on_a_message_that_is_not_that_report_card_does_nothing(aconn):
    report_id = await _saved_card(aconn)
    for click, wrong_id in (
        (_Click(aconn, message_id=999), report_id),
        (_Click(aconn, channel_id=11), report_id),
        (_Click(aconn), report_id + 1000),
    ):
        await TriageButton("deny", wrong_id).callback(click)
        assert click.edits == []
        ((args, kwargs),) = click.messages
        assert "no longer" in args[0] and kwargs["ephemeral"]
    assert await _status(aconn, report_id) == "new"


async def test_opening_the_full_report_keeps_the_decision_on_the_card(aconn):
    report_id = await _saved_card(aconn, "triaged")
    click = _Click(aconn)
    await CardToggle("open", report_id).callback(click)
    view = click.edits[0]["view"]
    assert "Approved" in card_text(view)
    assert card_buttons(view) == [
        f"card:close:{report_id}",
        f"card:undo:{report_id}",
        f"card:who:{report_id}",
    ]


async def test_a_click_with_no_message_or_channel_does_nothing(aconn):
    report_id = await _saved_card(aconn)
    no_message, no_channel = _Click(aconn), _Click(aconn, channel_id=None)
    no_message.message = None
    for click in (no_message, no_channel):
        await TriageButton("deny", report_id).callback(click)
        assert click.edits == []
        ((args, kwargs),) = click.messages
        assert "no longer" in args[0] and kwargs["ephemeral"]
    assert await _status(aconn, report_id) == "new"


def test_the_buttons_are_set_apart_from_the_card_even_when_there_is_no_status_line():
    view = card_view(5, _report(), REF, status="in_progress")  # no note, but the Full report button
    children = list(view.children[0].children)
    assert isinstance(children[-2], discord.ui.Separator)
    assert isinstance(children[-1], discord.ui.ActionRow)
