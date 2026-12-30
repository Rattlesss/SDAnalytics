"""The locked channel's message: two buttons that open the same private /report panel."""

from __future__ import annotations

import re
from types import SimpleNamespace

import discord
import pytest

from fakes import FakeBot, FakeInteraction, FakePool, card_buttons
from feedback_pipeline.bot import maintenance as mt
from feedback_pipeline.bot import report_panel as rp
from feedback_pipeline.bot.__main__ import FeedbackBot, register_commands
from feedback_pipeline.bot.report_draft import IDLE_TIMEOUT, LICENSE_URL, PRIVACY_URL
from feedback_pipeline.bot.report_entry import (
    ABOUT,
    ENTRY_TEMPLATE,
    LINKS,
    MAKE,
    EntryButton,
    entry_view,
    open_report_panel,
)


class _Click(FakeInteraction):
    def __init__(self, bot, user_id=7):
        super().__init__()
        self.client, self.user = bot, SimpleNamespace(id=user_id)


class _Bot(FakeBot):
    def __init__(self):
        super().__init__()
        self.report_panels = mt.PanelRegistry()


def _text(view):
    return "\n".join(i.content for i in view.walk_children() if isinstance(i, discord.ui.TextDisplay))


# --- the message ----------------------------------------------------------------------------


def test_the_message_has_a_button_for_a_bug_and_one_for_a_suggestion():
    view = entry_view()
    assert card_buttons(view) == ["report:start:bug", "report:start:suggestion"]
    labels = [i.item.label for i in view.walk_children() if isinstance(i, EntryButton)]
    assert labels == ["Report a bug", "Suggest something"]
    buttons = [i.item for i in view.walk_children() if isinstance(i, EntryButton)]
    assert [str(b.emoji) for b in buttons] == ["🐞", "💡"]
    assert all(b.style == discord.ButtonStyle.primary for b in buttons)


def _cards(view):
    return [c for c in view.children if isinstance(c, discord.ui.Container)]


def _card_text(card):
    return "\n".join(i.content for i in card.walk_children() if isinstance(i, discord.ui.TextDisplay))


def test_the_message_is_three_cards_about_links_and_buttons_in_that_order():
    about, links, make = _cards(entry_view())
    assert _card_text(about) == ABOUT
    assert _card_text(links) == LINKS
    assert _card_text(make) == MAKE
    # only the last card holds the buttons, so the first two are plain reading
    assert not [i for i in about.walk_children() if isinstance(i, discord.ui.Button | EntryButton)]
    assert not [i for i in links.walk_children() if isinstance(i, discord.ui.Button | EntryButton)]
    assert [i.kind for i in make.walk_children() if isinstance(i, EntryButton)] == ["bug", "suggestion"]


def test_the_about_card_says_what_it_is_in_the_projects_words():
    assert ABOUT.startswith("## SDAnalytics\nSDAnalytics is SurrounDead's bug and suggestion tracker.")
    for phrase in (
        "replaces the old report threads",
        "but there's only so much a thread can do. With this new bot",
        "An internal dashboard is also made using this data",
        "nobody but moderators and staff can see what you wrote",
        "removed shortly after the report is closed",
        "aims to comply with GDPR and California privacy law",
    ):
        assert phrase in ABOUT
    assert "\\" not in ABOUT + LINKS + MAKE  # real line breaks, not typed backslashes


def test_the_links_are_short_and_are_the_pages_the_report_panel_uses_and_do_not_unfurl():
    assert f"- [Privacy page](<{PRIVACY_URL}>)\n" in LINKS
    assert f"- [Licensing](<{LICENSE_URL}>)\n" in LINKS
    assert "`/my-data`" in LINKS and "`/forget-me`" in LINKS
    assert "days" not in ABOUT + LINKS + MAKE  # retention periods live in the policy only


def test_the_draft_timeout_on_the_card_is_the_real_one():
    assert f"Drafts are deleted after {IDLE_TIMEOUT // 60} minutes of inactivity." in MAKE
    assert "15 minutes" in MAKE  # and it is currently fifteen, as the panel itself says
    assert "No data is permanently stored until you hit **Submit**." in MAKE


def test_the_cards_have_their_own_colors_and_the_buttons_have_room_above_and_below():
    about, links, make = _cards(entry_view())
    assert about.accent_color == links.accent_color == discord.Color.light_grey()
    assert make.accent_color == discord.Color.blurple()
    text, above, row, below = make.children  # exactly this, in this order
    assert isinstance(text, discord.ui.TextDisplay) and isinstance(row, discord.ui.ActionRow)
    large = discord.SeparatorSpacing.large
    assert (above.spacing, above.visible) == (large, True)  # a line, then space, before the buttons
    assert (below.spacing, below.visible) == (large, False)  # space only, after them


def test_the_whole_message_fits_discords_text_limit():
    assert entry_view().content_length() < 4000


def test_the_button_ids_survive_a_restart_and_only_two_kinds_exist():
    assert re.fullmatch(ENTRY_TEMPLATE, "report:start:bug")["kind"] == "bug"
    assert re.fullmatch(ENTRY_TEMPLATE, "report:start:suggestion")["kind"] == "suggestion"
    for other in ("report:start:", "report:start:ban", "report:start:bug:1", "xreport:start:bug"):
        assert re.fullmatch(ENTRY_TEMPLATE, other) is None


async def test_the_id_is_read_back_into_a_working_button():
    button = await EntryButton.from_custom_id(None, None, re.fullmatch(ENTRY_TEMPLATE, "report:start:bug"))
    assert button.kind == "bug"


# --- a click --------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["bug", "suggestion"])
async def test_a_click_opens_the_private_panel_already_on_that_kind(kind):
    bot = _Bot()
    click = _Click(bot)
    await EntryButton(kind).callback(click)
    ((_args, kwargs),) = click.messages
    panel = kwargs["view"]
    assert kwargs["ephemeral"] is True and isinstance(panel, rp.ReportPanel)
    assert panel.draft.kind == kind and bot.report_panels[7] is panel
    panel.timer.cancel()


async def test_the_panel_is_tied_to_the_click_and_a_saved_screenshot_comes_with_it():
    bot = _Bot()
    first = _Click(bot)
    await open_report_panel(bot, first, "bug")
    first.messages[0][1]["view"].draft.screenshot = (b"\x89PNG", "image/png")
    second = _Click(bot)
    await open_report_panel(bot, second, "bug")
    panel = second.messages[0][1]["view"]
    assert panel.last_interaction is second  # the idle clock can edit this message when it expires
    assert [f.filename for f in second.messages[0][1]["files"]] == ["screenshot.png"]
    panel.timer.cancel()
    # and with no screenshot nothing is attached
    third = _Click(_Bot())
    await open_report_panel(third.client, third, "bug")
    assert third.messages[0][1]["files"] is discord.utils.MISSING
    third.messages[0][1]["view"].timer.cancel()


async def test_a_panel_opened_by_a_moderator_is_marked_staff_and_one_opened_by_a_player_is_not():
    bot = _Bot()
    player, moderator = _Click(bot, 1), _Click(bot, 2)
    moderator.user = SimpleNamespace(id=2, guild_permissions=discord.Permissions(ban_members=True))
    await open_report_panel(bot, player, "bug")
    await open_report_panel(bot, moderator, "bug")
    assert bot.report_panels[1].is_staff is False and bot.report_panels[2].is_staff is True
    for panel in bot.report_panels.values():
        panel.timer.cancel()


async def test_a_click_keeps_what_the_person_had_already_written():
    bot = _Bot()
    first = _Click(bot)
    await open_report_panel(bot, first, "bug")
    old = first.messages[0][1]["view"]
    old.draft.title = "half written"
    second = _Click(bot)
    await open_report_panel(bot, second, "suggestion")
    new = second.messages[0][1]["view"]
    assert new is not old and old.state == "replaced"
    assert new.draft.title == "half written" and new.draft.kind == "suggestion"
    new.timer.cancel()


async def test_without_a_kind_the_panel_asks_which():
    bot = _Bot()
    click = _Click(bot)
    await open_report_panel(bot, click, None)
    panel = click.messages[0][1]["view"]
    assert panel.draft.kind is None
    panel.timer.cancel()


async def test_a_click_is_asked_to_wait_while_the_bot_updates(bot_state_dir):
    (bot_state_dir / mt.DRAINING).touch()
    bot = _Bot()
    click = _Click(bot)
    await EntryButton("bug").callback(click)
    ((args, kwargs),) = click.messages
    assert args == (mt.UPDATING,) and kwargs == {"ephemeral": True} and 7 not in bot.report_panels


async def test_a_click_is_told_when_too_many_people_are_writing():
    bot = _Bot()
    for user in range(mt.MAX_OPEN_DRAFTS):
        await open_report_panel(bot, _Click(bot, user), "bug")
    click = _Click(bot, 99)
    await EntryButton("bug").callback(click)
    ((args, kwargs),) = click.messages
    assert args == (mt.BUSY,) and kwargs == {"ephemeral": True} and 99 not in bot.report_panels
    for panel in bot.report_panels.values():
        panel.timer.cancel()


# --- /post-report-panel ---------------------------------------------------------------------


def _perms(**overrides):
    values = {"view_channel": True, "send_messages": True}
    values.update(overrides)
    return SimpleNamespace(**values)


class _Channel:
    mention = "#moderation-support"

    def __init__(self, mine=None, everyone=None, channel_id=60):
        self.id = channel_id
        self.guild = SimpleNamespace(me="me", default_role="everyone")
        self._perms = {"me": mine or _perms(), "everyone": everyone or _perms(send_messages=False)}
        self.sent = []

    def permissions_for(self, who):
        return self._perms[who]

    async def send(self, **kwargs):
        self.sent.append(kwargs)


@pytest.fixture
def command(aconn):
    bot = FeedbackBot(database_url="postgresql://unused", guild_id=1)
    bot.pool = FakePool(aconn)
    register_commands(bot)
    return bot.tree.get_command("post-report-panel")


def test_only_people_who_can_manage_the_server_see_the_command(command):
    assert command.default_permissions.ban_members is True
    assert command.guild_only is True


async def test_the_message_is_posted_with_no_pings_and_the_admin_is_told(command):
    channel, click = _Channel(), FakeInteraction()
    await command.callback(click, channel)
    ((post,),) = [[c] for c in channel.sent]
    assert card_buttons(post["view"]) == ["report:start:bug", "report:start:suggestion"]
    assert post["allowed_mentions"].everyone is False
    ((args, kwargs),) = click.messages
    assert "#moderation-support" in args[0] and kwargs["ephemeral"] is True
    assert args[0] == "Posted the report buttons in #moderation-support."  # already locked: no warning


async def test_it_warns_when_everyone_can_still_type_in_the_channel(command):
    channel, click = _Channel(everyone=_perms(send_messages=True)), FakeInteraction()
    await command.callback(click, channel)
    assert channel.sent  # still posted
    text = click.messages[0][0][0]
    assert "\n**Note:** everyone can still send messages" in text and "\\" not in text


async def test_it_names_what_is_missing_and_posts_nothing_when_it_cannot_send(command):
    channel = _Channel(mine=_perms(send_messages=False, view_channel=False))
    click = FakeInteraction()
    await command.callback(click, channel)
    assert channel.sent == []
    text = click.messages[0][0][0]
    assert "View Channel" in text and "Send Messages" in text


async def test_a_failed_post_is_reported_not_raised(command):
    class _Broken(_Channel):
        async def send(self, **kwargs):
            raise discord.HTTPException(SimpleNamespace(status=500, reason="x"), "boom")

    click = FakeInteraction()
    await command.callback(click, _Broken())
    assert "couldn't post" in click.messages[0][0][0].lower()


async def test_it_refuses_the_channel_where_report_cards_go(command, aconn):
    from feedback_pipeline.bot import repository as repo

    await repo.set_report_channel(aconn, 77)
    channel, click = _Channel(channel_id=77), FakeInteraction()
    await command.callback(click, channel)
    assert channel.sent == []  # report text and screenshots must never share a room with the public buttons
    assert "report cards" in click.messages[0][0][0] and "different channel" in click.messages[0][0][0]


async def test_it_posts_when_the_report_channel_is_somewhere_else_or_not_set_yet(command, aconn):
    from feedback_pipeline.bot import repository as repo

    for report_channel in (None, 77):
        if report_channel:
            await repo.set_report_channel(aconn, report_channel)
        channel = _Channel(channel_id=60)
        await command.callback(FakeInteraction(), channel)
        assert len(channel.sent) == 1
