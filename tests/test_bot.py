"""Bot tests that run without Discord: validation, embeds, command wiring, and the
database layer (against the throwaway migrated database)."""

from __future__ import annotations

import psycopg
import pytest

from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.staff import bug_embed
from feedback_pipeline.bot.validation import blank_to_none, check_image, parse_option_id


# --- validation -----------------------------------------------------------------------

@pytest.mark.parametrize("content_type, size, ok", [
    ("image/png", 1000, True),
    ("image/jpeg", 8 * 1024 * 1024, True),
    ("image/webp; charset=binary", 10, True),
    ("image/gif", 1000, False),
    ("video/mp4", 1000, False),
    (None, 1000, False),
    ("image/png", 8 * 1024 * 1024 + 1, False),
    ("image/png", 0, False),
])
def test_check_image(content_type, size, ok):
    assert (check_image(content_type, size) is None) == ok


def test_blank_to_none():
    assert blank_to_none("  ") is None
    assert blank_to_none(None) is None
    assert blank_to_none(" hi ") == "hi"


def test_parse_option_id():
    assert parse_option_id("12") == 12
    assert parse_option_id("vehicles") is None
    assert parse_option_id(None) is None


# --- staff embed ------------------------------------------------------------------------

def test_embed_has_details_and_no_reporter_identity():
    ref = repo.ReferenceData(bug_types=[repo.Option(1, "crash")], systems=[repo.Option(2, "vehicles")])
    bug = repo.NewBug(title="Car explodes", description="It explodes", bug_type_id=1, system_id=2,
                      steps_to_reproduce="1. drive")
    embed = bug_embed(42, bug, ref, "shot.png")
    fields = {f.name: f.value for f in embed.fields}

    assert embed.title == "Bug #42: Car explodes"
    assert fields["Type"] == "crash" and fields["System"] == "vehicles" and fields["Location"] == "—"
    assert fields["Steps to reproduce"] == "1. drive"
    assert "Expected" not in fields
    assert embed.image.url == "attachment://shot.png"
    text = str(embed.to_dict()).lower()
    assert "reporter" not in text and "user" not in text


def test_embed_clips_long_text():
    bug = repo.NewBug(title="t" * 300, description="d" * 5000, bug_type_id=1)
    embed = bug_embed(1, bug, repo.ReferenceData())
    assert len(embed.title) <= 256 and len(embed.description) <= 4000


# --- command wiring -----------------------------------------------------------------------

def test_bug_command_is_registered_with_expected_options():
    from feedback_pipeline.bot.__main__ import FeedbackBot, register_commands

    bot = FeedbackBot(database_url="postgresql://unused", guild_id=1, staff_channel_id=2)
    register_commands(bot)
    command = bot.tree.get_command("bug")
    params = {p.name: p.required for p in command.parameters}
    assert params == {"bug_type": True, "system": True, "platform": True, "version": True,
                      "location": False, "screenshot": False}


# --- database layer -----------------------------------------------------------------------

@pytest.fixture
async def aconn(migrated_url):
    conn = await psycopg.AsyncConnection.connect(migrated_url)
    try:
        yield conn
    finally:
        await conn.rollback()
        await conn.close()


async def test_reference_data_loads_seeds(aconn):
    ref = await repo.load_reference_data(aconn)
    assert len(ref.systems) == 14 and len(ref.locations) == 25
    assert [v.name for v in ref.versions] == ["0.8.0b", "0.8.0"]   # supported only, newest first
    assert ref.get("systems", ref.systems[0].id) == ref.systems[0]


async def test_create_bug_saves_report_and_reporter(aconn):
    ref = await repo.load_reference_data(aconn)
    bug = repo.NewBug(title="t", description="d", bug_type_id=ref.bug_types[0].id,
                      system_id=ref.systems[0].id, version_id=ref.versions[0].id,
                      steps_to_reproduce="1. x")
    report_id = await repo.create_bug(aconn, 555, bug)

    row = await (await aconn.execute(
        "SELECT b.kind, b.steps_to_reproduce, r.discord_uid FROM bugs b JOIN reporters r ON r.id = b.reporter_id "
        "WHERE b.id = %s", (report_id,))).fetchone()
    assert row == ("bug", "1. x", 555)


async def test_same_user_reuses_reporter_row(aconn):
    bug = repo.NewBug(title="t", description="d", bug_type_id=1)
    await repo.create_bug(aconn, 777, bug)
    await repo.create_bug(aconn, 777, bug)
    count = (await (await aconn.execute(
        "SELECT count(*) FROM reporters WHERE discord_uid = 777")).fetchone())[0]
    assert count == 1


async def test_add_attachment(aconn):
    report_id = await repo.create_bug(aconn, 1, repo.NewBug(title="t", description="d", bug_type_id=1))
    await repo.add_attachment(aconn, report_id, 10, 20, "shot.png", "image/png", 1234)
    row = await (await aconn.execute(
        "SELECT discord_channel_id, discord_message_id FROM attachments WHERE report_id = %s",
        (report_id,))).fetchone()
    assert row == (10, 20)


# --- staff post + screenshot recording (regression) -------------------------------------

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 50


class _FakeScreenshot:
    """Stands in for a discord.Attachment. content_type is what Discord claims
    (from the extension); data is what's really in the file."""

    def __init__(self, data=PNG_BYTES, content_type="image/png"):
        self.data = data
        self.content_type = content_type
        self.size = len(data)

    async def read(self):
        return self.data


class _FakeMessage:
    def __init__(self):
        self.id = 20
        self.channel = type("C", (), {"id": 10})()
        # Discord leaves this empty when the image is shown inside an embed.
        self.attachments = []


class _FakeChannel:
    def __init__(self):
        self.sent = []

    async def send(self, **kwargs):
        self.sent.append(kwargs)
        return _FakeMessage()


class _FakePool:
    def __init__(self, conn):
        self.conn = conn

    def connection(self):
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def _cm():
            yield self.conn
        return _cm()


class _FakeBot:
    def __init__(self, conn):
        self.pool = _FakePool(conn)
        self.ref = repo.ReferenceData()
        self.channel = _FakeChannel()

    async def staff_channel(self):
        return self.channel


async def test_screenshot_is_recorded_when_shown_in_embed(aconn):
    from feedback_pipeline.bot.__main__ import BugModal

    report_id = await repo.create_bug(aconn, 1, repo.NewBug(title="t", description="d", bug_type_id=1))
    bot = _FakeBot(aconn)
    modal = BugModal(bot, {}, _FakeScreenshot())

    note = await modal.post_to_staff(report_id, repo.NewBug(title="t", description="d", bug_type_id=1))

    assert note == ""   # no "couldn't be saved" message
    filename = f"bug-{report_id}.png"   # our own name, never the uploader's
    assert bot.channel.sent[0]["embed"].image.url == f"attachment://{filename}"
    row = await (await aconn.execute(
        "SELECT discord_channel_id, discord_message_id, filename, content_type, size_bytes "
        "FROM attachments WHERE report_id = %s", (report_id,))).fetchone()
    assert row == (10, 20, filename, "image/png", len(PNG_BYTES))


async def test_no_screenshot_records_nothing(aconn):
    from feedback_pipeline.bot.__main__ import BugModal

    report_id = await repo.create_bug(aconn, 1, repo.NewBug(title="t", description="d", bug_type_id=1))
    bot = _FakeBot(aconn)
    note = await BugModal(bot, {}, None).post_to_staff(
        report_id, repo.NewBug(title="t", description="d", bug_type_id=1))

    assert note == ""
    count = (await (await aconn.execute(
        "SELECT count(*) FROM attachments WHERE report_id = %s", (report_id,))).fetchone())[0]
    assert count == 0


async def test_renamed_non_image_is_not_posted_or_recorded(aconn):
    """A file renamed to .png (Discord reports image/png) but containing something else."""
    from feedback_pipeline.bot.__main__ import BugModal

    report_id = await repo.create_bug(aconn, 1, repo.NewBug(title="t", description="d", bug_type_id=1))
    bot = _FakeBot(aconn)
    fake = _FakeScreenshot(data=b"MZ\x90\x00 this is really an exe", content_type="image/png")
    note = await BugModal(bot, {}, fake).post_to_staff(
        report_id, repo.NewBug(title="t", description="d", bug_type_id=1))

    assert "wasn't a valid" in note
    sent = bot.channel.sent[0]
    assert "file" not in sent or sent["file"] is discord_missing()   # report posted, no file
    assert sent["embed"].image.url is None
    count = (await (await aconn.execute(
        "SELECT count(*) FROM attachments WHERE report_id = %s", (report_id,))).fetchone())[0]
    assert count == 0


def discord_missing():
    import discord
    return discord.utils.MISSING


@pytest.mark.parametrize("data, expected", [
    (b"\x89PNG\r\n\x1a\n...", "image/png"),
    (b"\xff\xd8\xff\xe0...", "image/jpeg"),
    (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"),
    (b"GIF89a...", None),
    (b"# markdown file", None),
    (b"MZ\x90\x00", None),
    (b"", None),
])
def test_sniff_image_type(data, expected):
    from feedback_pipeline.bot.validation import sniff_image_type
    assert sniff_image_type(data) == expected
