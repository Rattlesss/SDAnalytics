"""The Who sent this? button: a private answer for staff, and nothing about it ever written to a channel."""

from __future__ import annotations

import re

import discord

from fakes import FakeBot, FakeInteraction, card_buttons, card_text
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.access import NOT_STAFF
from feedback_pipeline.bot.card_toggle import CardToggle, card_view
from feedback_pipeline.bot.card_who import GONE, NOBODY, WHO_TEMPLATE, WhoButton

CHANNEL, MESSAGE = 10, 77
REF = repo.ReferenceData(systems=[repo.Option(2, "enemies & ai")])
REPORTER = 424242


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


async def _saved_card(conn):
    report = repo.NewReport(title="Bitten", description="I got bit", bug_type_id=1, system_id=1)
    report_id = await repo.create_report(conn, REPORTER, report)
    await repo.add_report_card(conn, report_id, CHANNEL, MESSAGE)
    return report_id


def _report():
    return repo.NewReport(title="Bitten", description="I got bit", bug_type_id=1, system_id=2)


# --- where the button is ----------------------------------------------------------------------


def test_the_full_report_has_the_button_and_the_short_card_does_not():
    assert "card:who:5" in card_buttons(card_view(5, _report(), REF, expanded=True))
    assert "card:who:5" not in card_buttons(card_view(5, _report(), REF))


def test_the_button_is_labeled_for_what_it_does():
    button = WhoButton(5).item
    assert (button.label, str(button.emoji), button.style) == (
        "Who sent this?",
        "👤",
        discord.ButtonStyle.secondary,
    )


def test_the_button_survives_a_restart_because_its_id_says_everything():
    match = re.fullmatch(WHO_TEMPLATE, "card:who:12")
    assert match and match["id"] == "12"
    assert re.fullmatch(WHO_TEMPLATE, "card:open:12") is None
    assert re.fullmatch(WHO_TEMPLATE, "card:who:12; DROP TABLE reports") is None


async def test_the_id_is_read_back_into_a_working_button():
    match = re.fullmatch(WHO_TEMPLATE, "card:who:12")
    assert (await WhoButton.from_custom_id(None, None, match)).report_id == 12


# --- pressing it ------------------------------------------------------------------------------


async def test_staff_get_the_reporter_as_a_private_silent_mention_and_the_card_is_untouched(aconn):
    report_id = await _saved_card(aconn)
    click = _Click(aconn)
    await WhoButton(report_id).callback(click)
    assert click.edits == []  # nothing is written onto the card
    ((args, kwargs),) = click.messages
    assert f"<@{REPORTER}>" in args[0]
    assert kwargs["ephemeral"] is True
    assert kwargs["allowed_mentions"].users is False and kwargs["allowed_mentions"].everyone is False


async def test_the_card_never_carries_the_reporter_even_when_opened(aconn):
    report_id = await _saved_card(aconn)
    click = _Click(aconn)
    await CardToggle("open", report_id).callback(click)
    assert str(REPORTER) not in card_text(click.edits[0]["view"])


async def test_someone_without_ban_members_learns_nothing(aconn):
    report_id = await _saved_card(aconn)
    click = _Click(aconn, staff=False)
    await WhoButton(report_id).callback(click)
    ((args, kwargs),) = click.messages
    assert args[0] == NOT_STAFF and kwargs["ephemeral"] and str(REPORTER) not in args[0]


async def test_once_the_id_is_removed_nobody_is_linked(aconn):
    report_id = await _saved_card(aconn)
    await aconn.execute("DELETE FROM reporters WHERE discord_uid = %s", (REPORTER,))  # /forget-me
    click = _Click(aconn)
    await WhoButton(report_id).callback(click)
    ((args, kwargs),) = click.messages
    assert args[0] == NOBODY and kwargs["ephemeral"] and "<@" not in args[0]


async def test_a_button_on_a_message_that_is_not_that_report_card_does_nothing(aconn):
    report_id = await _saved_card(aconn)
    for click, wrong_id in (
        (_Click(aconn, message_id=999), report_id),
        (_Click(aconn, channel_id=11), report_id),
        (_Click(aconn), report_id + 1000),
    ):
        await WhoButton(wrong_id).callback(click)
        ((args, kwargs),) = click.messages
        assert args[0] == GONE and kwargs["ephemeral"] and str(REPORTER) not in args[0]


async def test_a_click_with_no_message_or_channel_does_nothing(aconn):
    report_id = await _saved_card(aconn)
    no_message, no_channel = _Click(aconn), _Click(aconn, channel_id=None)
    no_message.message = None
    for click in (no_message, no_channel):
        await WhoButton(report_id).callback(click)
        ((args, kwargs),) = click.messages
        assert args[0] == GONE and kwargs["ephemeral"] is True
