"""The Full report / Collapse button on a staff card, rebuilt from the saved report each time."""

from __future__ import annotations

import re
from datetime import UTC, datetime

import discord

from fakes import FakeBot, FakeInteraction, card_buttons, card_images, card_text
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.card_toggle import CARD_TOGGLE_TEMPLATE, CardToggle, card_view

CHANNEL, MESSAGE = 10, 77
REF = repo.ReferenceData(systems=[repo.Option(2, "enemies & ai")])


class _Click(FakeInteraction):
    def __init__(self, conn, message_id=MESSAGE, channel_id=CHANNEL):
        super().__init__()
        self.client = FakeBot(conn)
        self.message = type("Message", (), {"id": message_id})()
        self.channel_id, self.guild_id = channel_id, 1


class _NoMessage(_Click):
    def __init__(self, conn):
        super().__init__(conn)
        self.message = None


async def _saved_card(conn, **fields):
    report = repo.NewReport(
        **{"title": "Bitten", "description": "I got bit", "bug_type_id": 1, "system_id": 1, **fields}
    )
    report_id = await repo.create_report(conn, 4242, report)
    await repo.add_report_card(conn, report_id, CHANNEL, MESSAGE)
    return report_id


def _report():
    return repo.NewReport(title="Bitten", description="I got bit", bug_type_id=1, system_id=2)


# --- what the button is -----------------------------------------------------------------------


def test_a_new_card_is_short_and_its_button_opens_the_full_report():
    view = card_view(5, _report(), REF)
    assert card_buttons(view)[0] == "card:open:5"
    assert "### Description" not in card_text(view)


def test_an_open_card_is_the_full_report_and_its_button_closes_it():
    view = card_view(5, _report(), REF, expanded=True)
    assert card_buttons(view)[0] == "card:close:5"
    assert "### Description" in card_text(view)


def test_the_buttons_are_labeled_for_what_they_do():
    opening, closing = CardToggle("open", 5).item, CardToggle("close", 5).item
    assert (opening.label, str(opening.emoji)) == ("Full report", "📖")
    assert (closing.label, str(closing.emoji)) == ("Collapse", "📕")
    assert opening.style == closing.style == discord.ButtonStyle.secondary


def test_the_button_survives_a_restart_because_its_id_says_everything():
    match = re.fullmatch(CARD_TOGGLE_TEMPLATE, "card:close:12")
    assert match and match["mode"] == "close" and match["id"] == "12"
    assert re.fullmatch(CARD_TOGGLE_TEMPLATE, "card:delete:12") is None
    assert re.fullmatch(CARD_TOGGLE_TEMPLATE, "card:open:12; DROP TABLE reports") is None


async def test_the_id_is_read_back_into_a_working_button():
    match = re.fullmatch(CARD_TOGGLE_TEMPLATE, "card:open:12")
    button = await CardToggle.from_custom_id(None, None, match)
    assert (button.mode, button.report_id) == ("open", 12)


# --- clicking it ------------------------------------------------------------------------------


async def test_opening_a_card_shows_the_full_report_with_a_close_button(aconn):
    report_id = await _saved_card(aconn, steps_to_reproduce="1. Walk")
    click = _Click(aconn)
    await CardToggle("open", report_id).callback(click)
    (edit,) = click.edits
    assert "### Steps to reproduce\n1. Walk" in card_text(edit["view"])
    assert card_buttons(edit["view"])[0] == f"card:close:{report_id}"


async def test_closing_a_card_goes_back_to_the_short_view(aconn):
    report_id = await _saved_card(aconn)
    click = _Click(aconn)
    await CardToggle("close", report_id).callback(click)
    (edit,) = click.edits
    assert "### " not in card_text(edit["view"])
    assert card_buttons(edit["view"])[0] == f"card:open:{report_id}"


async def test_the_card_is_rebuilt_from_the_saved_report_with_tidy_names(aconn):
    (mac,) = await (await aconn.execute("SELECT id FROM platforms WHERE name = 'macOS'")).fetchone()
    report_id = await _saved_card(aconn, platform_id=mac)
    click = _Click(aconn)
    await CardToggle("open", report_id).callback(click)
    text = card_text(click.edits[0]["view"])
    assert "**Platform** · macOS" in text and "-# Reported <t:" in text
    assert "4242" not in text  # the reporter is never read, let alone shown


async def test_a_button_on_a_message_that_is_not_that_report_card_does_nothing(aconn):
    report_id = await _saved_card(aconn)
    for click, wrong_id in (
        (_Click(aconn, message_id=999), report_id),  # not the message the card was posted as
        (_Click(aconn, channel_id=11), report_id),  # not the channel either
        (_Click(aconn), report_id + 1000),  # a button for some other report
        (_Click(aconn, channel_id=None), report_id),  # a click with no channel
        (_NoMessage(aconn), report_id),  # a click with no message
    ):
        await CardToggle("open", wrong_id).callback(click)
        assert click.edits == []
        ((args, kwargs),) = click.messages
        assert "no longer" in args[0] and kwargs["ephemeral"]


async def test_a_screenshot_posted_with_this_card_is_shown_in_both_views(aconn):
    report_id = await _saved_card(aconn)
    await repo.add_attachment(aconn, report_id, CHANNEL, MESSAGE, "bug-1.png", "image/png", 10)
    for mode in ("open", "close"):
        click = _Click(aconn)
        await CardToggle(mode, report_id).callback(click)
        assert card_images(click.edits[0]["view"]) == ["attachment://bug-1.png"]


async def test_a_screenshot_posted_elsewhere_is_linked_not_shown(aconn):
    report_id = await _saved_card(aconn)
    await repo.add_attachment(aconn, report_id, 55, 66, "bug-1.png", "image/png", 10)
    click = _Click(aconn)
    await CardToggle("open", report_id).callback(click)
    view = click.edits[0]["view"]
    assert card_images(view) == []
    assert "[Screenshot in the original post](https://discord.com/channels/1/55/66)" in card_text(view)


# --- reading a card back ----------------------------------------------------------------------


async def test_a_stored_card_comes_back_with_its_report_and_time(aconn):
    report_id = await _saved_card(aconn, steps_to_reproduce="1. Walk")
    stored = await repo.card_on_message(aconn, report_id, CHANNEL, MESSAGE)
    assert stored.report.title == "Bitten" and stored.report.steps_to_reproduce == "1. Walk"
    assert isinstance(stored.created_at, datetime) and stored.created_at.tzinfo is not None
    assert stored.created_at <= datetime.now(UTC)
    assert stored.screenshot is None
    assert await repo.card_on_message(aconn, report_id, CHANNEL, MESSAGE + 1) is None
