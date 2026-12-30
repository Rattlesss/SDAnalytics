"""Shared set-up for the release-note tests: a changelog on demand, a fake channel, a test bot."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import discord
import pytest

from feedback_pipeline.bot import changelog as cl
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.__main__ import FeedbackBot, register_commands


def entry_text(version, line="- a change"):
    return f">>> # Feedback Bot v{version}\n-# December 21, 2026 · pre-release\n\n## Added\n{line}"


@pytest.fixture
def releases(tmp_path, monkeypatch):
    """Write a changelog with these versions (any order) and make the bot read it."""

    def _write(*versions, line="- a change"):
        ordered = sorted(versions, key=cl.parse_version, reverse=True)
        path = tmp_path / "CHANGELOG-DISCORD.md"
        path.write_text("# Changelog\n\n" + "\n\n".join(entry_text(v, line) for v in ordered) + "\n")
        monkeypatch.setattr(cl, "CHANGELOG_PATH", path)

    return _write


class Pool:
    def __init__(self, conn):
        self.conn = conn

    def connection(self):
        @asynccontextmanager
        async def _cm():
            yield self.conn

        return _cm()


def refusal(status=403):
    cls = discord.Forbidden if status == 403 else discord.NotFound
    return cls(SimpleNamespace(status=status, reason="no"), "refused")


class Channel:
    def __init__(self, channel_id=70, fail_after=None, fail_with=None):
        self.id, self.mention, self.sent = channel_id, f"#notes{channel_id}", []
        self.fail_after, self.fail_with = fail_after, fail_with or refusal()
        self.guild = SimpleNamespace(me="me")
        self.allowed = SimpleNamespace(view_channel=True, send_messages=True)

    def permissions_for(self, who):
        return self.allowed

    async def send(self, content, **kwargs):
        await asyncio.sleep(0)  # lets a second run interleave, like a real network call
        if self.fail_after is not None and len(self.sent) >= self.fail_after:
            raise self.fail_with
        self.sent.append((content, kwargs))
        return SimpleNamespace(id=1000 + len(self.sent))


class Response:
    def __init__(self):
        self.sent, self.deferred = [], False

    async def send_message(self, *args, **kwargs):
        self.sent.append(args[0])

    async def defer(self, **kwargs):
        self.deferred = True


class Interaction:
    def __init__(self):
        self.response, self.followups = Response(), []
        self.followup = SimpleNamespace(send=self._followup)

    async def _followup(self, message, **kwargs):
        self.followups.append(message)


@pytest.fixture
def bot(aconn):
    bot = FeedbackBot(database_url="postgresql://unused", guild_id=1)
    bot.pool = Pool(aconn)
    register_commands(bot)
    return bot


def use(bot, channel):
    bot.get_channel = lambda channel_id: channel if channel_id == channel.id else None


def run(bot, name, interaction, *args, **kwargs):
    return bot.tree.get_command(name).callback(interaction, *args, **kwargs)


async def choose(bot, aconn, channel, after):
    """Set the channel directly, as if /set-changelog-channel ran when `after` was the newest version."""
    use(bot, channel)
    await repo.set_changelog_channel(aconn, channel.id, after)


def sent_versions(channel):
    return [content.splitlines()[0].removeprefix(cl.PREFIX) for content, _ in channel.sent]


def logged(caplog):
    """The exact messages the bot logged, nothing else."""
    return [record.getMessage() for record in caplog.records if record.name == "feedback_bot"]
