"""/refresh-report-panel: bring the public buttons message up to date in place, without reposting it."""

from __future__ import annotations

from types import SimpleNamespace

import discord
import pytest

from fakes import FakeInteraction, FakePool, card_buttons
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.__main__ import FeedbackBot, register_commands
from feedback_pipeline.bot.report_entry_refresh import is_panel, panel_address

GUILD, CHANNEL, MESSAGE, ME = 1, 60, 555, 99
LINK = f"https://discord.com/channels/{GUILD}/{CHANNEL}/{MESSAGE}"


def _button(custom_id=None, url=None):
    """A real button component, as Discord sends it (a link button has a url and no custom id)."""
    data = {"type": 2, "style": 5 if url else 1, "label": "x"}
    data.update({"url": url} if url else {"custom_id": custom_id})
    return discord.components.Button(data)


def _panel_components():
    row = SimpleNamespace(children=[_button("report:start:bug"), _button("report:start:suggestion")])
    return [SimpleNamespace(children=[SimpleNamespace(), row])]  # a container: bare text, then the buttons


class _Message:
    def __init__(self, author=ME, components=None, fail=None):
        self.author = SimpleNamespace(id=author)
        self.components = _panel_components() if components is None else components
        self.fail, self.edits = fail, []

    async def edit(self, **kwargs):
        if self.fail:
            raise self.fail
        self.edits.append(kwargs)


class _Channel:
    id = CHANNEL
    mention = "#bugs-suggestions"

    def __init__(self, message=None, missing=False):
        self.message, self.missing = message, missing

    async def fetch_message(self, message_id):
        assert message_id == MESSAGE
        if self.missing or self.message is None:
            raise discord.NotFound(SimpleNamespace(status=404, reason="x"), "gone")
        return self.message


@pytest.fixture
def bot(aconn):
    bot = FeedbackBot(database_url="postgresql://unused", guild_id=GUILD)
    bot.pool = FakePool(aconn)
    bot._connection.user = SimpleNamespace(id=ME)
    bot.channels = {}
    bot.get_channel = lambda channel_id: bot.channels.get(channel_id)
    register_commands(bot)
    return bot


@pytest.fixture
def command(bot):
    return bot.tree.get_command("refresh-report-panel")


async def _run(command, text=LINK):
    click = FakeInteraction()
    await command.callback(click, text)
    ((args, kwargs),) = click.messages
    assert kwargs["ephemeral"] is True
    return args[0]


# --- reading the link --------------------------------------------------------------------------


def test_a_message_link_gives_its_channel_and_message():
    assert panel_address(LINK, GUILD) == (CHANNEL, MESSAGE)
    assert panel_address(f"  {LINK}  ", GUILD) == (CHANNEL, MESSAGE)
    assert panel_address(LINK.replace("discord.com", "ptb.discord.com"), GUILD) == (CHANNEL, MESSAGE)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not a link",
        f"https://discord.com/channels/2/{CHANNEL}/{MESSAGE}",  # some other server
        f"https://discord.com/channels/@me/{CHANNEL}/{MESSAGE}",  # a DM
        f"https://example.com/channels/{GUILD}/{CHANNEL}/{MESSAGE}",
        f"{LINK}/extra",
        f"see {LINK}",
    ],
)
def test_anything_that_is_not_a_link_into_this_server_is_refused(text):
    assert panel_address(text, GUILD) is None


def test_only_a_message_from_the_bot_with_the_report_buttons_counts_as_the_panel():
    assert is_panel(_Message(), ME)
    assert not is_panel(_Message(author=5), ME)  # somebody else's message
    assert not is_panel(_Message(components=[]), ME)  # the bot's, but no buttons (an announcement)
    other = [SimpleNamespace(children=[_button("card:open:3"), _button("report:start")])]
    assert not is_panel(_Message(components=other), ME)  # the bot's, but a report card


def test_buttons_are_found_however_deep_they_sit():
    section = SimpleNamespace(children=[], accessory=_button("report:start:bug"))
    assert is_panel(_Message(components=[SimpleNamespace(children=[section])]), ME)
    assert is_panel(_Message(components=[_button("report:start:suggestion")]), ME)  # a lone top-level button


def test_link_buttons_and_text_alone_do_not_make_a_panel():
    links = [SimpleNamespace(children=[_button(url="https://example.com"), SimpleNamespace()])]
    assert not is_panel(_Message(components=links), ME)
    assert not is_panel(_Message(components=[SimpleNamespace()]), ME)


# --- the command -------------------------------------------------------------------------------


def test_the_command_is_for_staff_in_the_server_only(command):
    assert command.default_permissions.ban_members is True and command.guild_only is True


async def test_the_old_panel_is_edited_in_place_with_the_current_text_and_no_pings(bot, command):
    message = _Message()
    bot.channels[CHANNEL] = _Channel(message)
    reply = await _run(command)
    ((edit,),) = [[e] for e in message.edits]
    assert card_buttons(edit["view"]) == ["report:start:bug", "report:start:suggestion"]
    assert edit["allowed_mentions"].everyone is False and edit["allowed_mentions"].users is False
    assert "Updated the report buttons" in reply and "#bugs-suggestions" in reply


async def test_a_bad_link_edits_nothing_and_says_what_to_paste(bot, command):
    message = _Message()
    bot.channels[CHANNEL] = _Channel(message)
    reply = await _run(command, "hello")
    assert message.edits == [] and "Copy Message Link" in reply


async def test_a_message_that_is_not_the_panel_is_never_edited(bot, command):
    for message in (_Message(author=5), _Message(components=[])):
        bot.channels[CHANNEL] = _Channel(message)
        reply = await _run(command)
        assert message.edits == [] and "isn't the report panel" in reply


async def test_it_will_not_touch_anything_in_the_report_cards_channel(bot, command, aconn):
    await repo.set_report_channel(aconn, CHANNEL)
    message = _Message()
    bot.channels[CHANNEL] = _Channel(message)
    reply = await _run(command)
    assert message.edits == [] and "report cards" in reply


async def test_a_channel_or_message_it_cannot_find_is_reported_not_raised(bot, command):
    assert "can't find that channel" in await _run(command)  # channel not known to the bot
    bot.channels[CHANNEL] = _Channel(missing=True)
    assert "can't find that message" in await _run(command)


async def test_a_message_it_is_not_allowed_to_read_or_edit_is_reported_not_raised(bot, command):
    class _Denied(_Channel):
        async def fetch_message(self, message_id):
            raise discord.Forbidden(SimpleNamespace(status=403, reason="x"), "no")

    bot.channels[CHANNEL] = _Denied()
    assert "can't find that message" in await _run(command)
    message = _Message(fail=discord.HTTPException(SimpleNamespace(status=500, reason="x"), "boom"))
    bot.channels[CHANNEL] = _Channel(message)
    assert "couldn't edit" in (await _run(command)).lower()
