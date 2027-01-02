"""Who may run which command. Staff commands are checked by the bot itself, not left to Discord's defaults."""

from __future__ import annotations

from types import SimpleNamespace

import discord
import pytest

from fakes import FakeInteraction
from feedback_pipeline.bot.__main__ import FeedbackBot, register_commands
from feedback_pipeline.bot.access import NOT_STAFF, PUBLIC_COMMANDS, StaffTree

STAFF_ONLY = {
    "report",
    "set-report-channel",
    "backfill",
    "set-changelog-channel",
    "backfill-changelog",
    "post-report-panel",
    "refresh-report-panel",
}


class _Interaction(FakeInteraction):
    def __init__(self, command, *, ban_members=False, member=True):
        super().__init__()
        self.command = SimpleNamespace(qualified_name=command) if command else None
        perms = discord.Permissions(ban_members=ban_members)
        self.user = SimpleNamespace(guild_permissions=perms) if member else SimpleNamespace()


@pytest.fixture
def tree():
    return StaffTree(discord.Client(intents=discord.Intents.none()))


def test_the_public_commands_are_exactly_the_two_privacy_ones():
    assert {"my-data", "forget-me"} == PUBLIC_COMMANDS


@pytest.mark.parametrize("command", sorted(PUBLIC_COMMANDS))
async def test_anyone_may_run_the_public_commands(tree, command):
    click = _Interaction(command)
    assert await tree.interaction_check(click) is True
    assert click.messages == []


@pytest.mark.parametrize("command", sorted(STAFF_ONLY))
async def test_a_member_without_manage_server_is_refused_with_a_private_message(tree, command):
    click = _Interaction(command)
    assert await tree.interaction_check(click) is False
    ((args, kwargs),) = click.messages
    assert args == (NOT_STAFF,) and kwargs == {"ephemeral": True}


@pytest.mark.parametrize("command", sorted(STAFF_ONLY))
async def test_staff_with_manage_server_may_run_staff_commands(tree, command):
    click = _Interaction(command, ban_members=True)
    assert await tree.interaction_check(click) is True
    assert click.messages == []


async def test_the_moderator_role_can_run_staff_commands_and_lower_staff_cannot(tree):
    moderator = discord.Permissions(
        view_channel=True, kick_members=True, ban_members=True, moderate_members=True, manage_messages=True
    )  # what the Moderator role has: no Manage Server, no Administrator
    junior = discord.Permissions(view_channel=True, kick_members=True, manage_messages=True)
    for perms, allowed in ((moderator, True), (junior, False), (discord.Permissions.all(), True)):
        click = _Interaction("backfill")
        click.user = SimpleNamespace(guild_permissions=perms)
        assert await tree.interaction_check(click) is allowed


async def test_manage_server_alone_is_not_enough(tree):
    click = _Interaction("backfill")
    click.user = SimpleNamespace(guild_permissions=discord.Permissions(manage_guild=True))
    assert await tree.interaction_check(click) is False


async def test_a_command_nobody_listed_is_staff_only_by_default(tree):
    click = _Interaction("some-future-command")
    assert await tree.interaction_check(click) is False
    assert click.messages[0][0] == (NOT_STAFF,)


async def test_a_user_with_no_server_permissions_at_all_is_refused(tree):
    click = _Interaction("backfill", member=False)  # e.g. a command run outside a server
    assert await tree.interaction_check(click) is False


async def test_an_interaction_that_is_not_a_command_is_refused(tree):
    click = _Interaction(None)
    assert await tree.interaction_check(click) is False


def test_the_bot_uses_the_checking_tree_and_every_registered_command_is_accounted_for():
    bot = FeedbackBot(database_url="postgresql://unused", guild_id=1)
    register_commands(bot)
    assert isinstance(bot.tree, StaffTree)
    names = {c.name for c in bot.tree.get_commands()}
    assert names == PUBLIC_COMMANDS | STAFF_ONLY  # a new command must be added to one list on purpose
    for name in STAFF_ONLY:  # Discord hides them from everyone else too (belt and braces)
        assert bot.tree.get_command(name).default_permissions.ban_members is True
    for name in PUBLIC_COMMANDS:
        assert bot.tree.get_command(name).default_permissions is None
