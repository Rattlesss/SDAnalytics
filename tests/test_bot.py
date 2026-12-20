"""Bot tests that run without Discord: validation, embeds, command wiring, and the
database layer (against the throwaway migrated database)."""

from __future__ import annotations

import asyncio
import io

import pytest
from PIL import Image

from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.cards import SCREENSHOT_LOST, clean_screenshot, post_report_card
from feedback_pipeline.bot.images import BadImage
from feedback_pipeline.bot.staff import report_embed
from feedback_pipeline.bot.validation import blank_to_none, check_image, parse_option_id

# --- validation -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "content_type, size, ok",
    [
        ("image/png", 1000, True),
        ("image/jpeg", 8 * 1024 * 1024, True),
        ("image/webp; charset=binary", 10, True),
        ("image/gif", 1000, True),
        ("image/heic", 1000, True),
        (None, 1000, True),  # no extension: decided by decoding
        ("application/octet-stream", 1000, True),
        ("video/mp4", 1000, False),
        ("text/markdown; charset=utf-8", 1000, False),
        ("image/svg+xml", 1000, False),
        ("image/png", 8 * 1024 * 1024 + 1, False),
        ("image/png", 0, False),
    ],
)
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
    bug = repo.NewReport(
        title="Car explodes",
        description="It explodes",
        bug_type_id=1,
        system_id=2,
        steps_to_reproduce="1. drive",
    )
    embed = report_embed(42, bug, ref, "shot.png")
    fields = {f.name: f.value for f in embed.fields}

    assert embed.title == "Bug #42: Car explodes"
    assert fields["Type"] == "crash" and fields["System"] == "vehicles" and fields["Location"] == "—"
    assert fields["Steps to reproduce"] == "1. drive"
    assert "Expected" not in fields
    assert embed.image.url == "attachment://shot.png"
    text = str(embed.to_dict()).lower()
    assert "reporter" not in text and "user" not in text


def test_embed_clips_long_text():
    bug = repo.NewReport(title="t" * 300, description="d" * 5000, bug_type_id=1)
    embed = report_embed(1, bug, repo.ReferenceData())
    assert len(embed.title) <= 256 and len(embed.description) <= 4000


# --- command wiring -----------------------------------------------------------------------


def test_bug_command_is_registered_with_expected_options():
    from feedback_pipeline.bot.__main__ import FeedbackBot, register_commands

    bot = FeedbackBot(database_url="postgresql://unused", guild_id=1)
    register_commands(bot)
    command = bot.tree.get_command("bug")
    params = {p.name: p.required for p in command.parameters}
    assert params == {
        "bug_type": True,
        "system": True,
        "platform": True,
        "version": True,
        "location": False,
        "screenshot": False,
    }


# --- database layer -----------------------------------------------------------------------


async def test_reference_data_loads_seeds(aconn):
    ref = await repo.load_reference_data(aconn)
    assert len(ref.systems) == 14 and len(ref.locations) == 25
    assert [v.name for v in ref.versions] == ["0.8.0b", "0.8.0"]  # supported only, newest first
    assert ref.get("systems", ref.systems[0].id) == ref.systems[0]


async def test_create_bug_saves_report_and_reporter(aconn):
    ref = await repo.load_reference_data(aconn)
    bug = repo.NewReport(
        title="t",
        description="d",
        bug_type_id=ref.bug_types[0].id,
        system_id=ref.systems[0].id,
        version_id=ref.versions[0].id,
        steps_to_reproduce="1. x",
    )
    report_id = await repo.create_report(aconn, 555, bug)

    row = await (
        await aconn.execute(
            "SELECT b.kind, b.steps_to_reproduce, r.discord_uid "
            "FROM bugs b JOIN reporters r ON r.id = b.reporter_id WHERE b.id = %s",
            (report_id,),
        )
    ).fetchone()
    assert row == ("bug", "1. x", 555)


async def test_same_user_reuses_reporter_row(aconn):
    bug = repo.NewReport(title="t", description="d", bug_type_id=1)
    await repo.create_report(aconn, 777, bug)
    await repo.create_report(aconn, 777, bug)
    count = (
        await (await aconn.execute("SELECT count(*) FROM reporters WHERE discord_uid = 777")).fetchone()
    )[0]
    assert count == 1


async def test_add_attachment(aconn):
    report_id = await repo.create_report(aconn, 1, repo.NewReport(title="t", description="d", bug_type_id=1))
    await repo.add_attachment(aconn, report_id, 10, 20, "shot.png", "image/png", 1234)
    row = await (
        await aconn.execute(
            "SELECT discord_channel_id, discord_message_id FROM attachments WHERE report_id = %s",
            (report_id,),
        )
    ).fetchone()
    assert row == (10, 20)


# --- staff post + screenshot recording (regression) -------------------------------------


def _picture(image_format, size=(32, 16), mode="RGB", **options) -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, size, "red").save(buffer, image_format, **options)
    return buffer.getvalue()


PNG_BYTES = _picture("PNG")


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
        self.posting = asyncio.Lock()

    async def report_channel(self):
        return self.channel


async def test_screenshot_is_recorded_when_shown_in_embed(aconn):
    report_id = await repo.create_report(aconn, 1, repo.NewReport(title="t", description="d", bug_type_id=1))
    bot = _FakeBot(aconn)
    screenshot = await clean_screenshot(_FakeScreenshot())

    note = await post_report_card(
        bot, report_id, repo.NewReport(title="t", description="d", bug_type_id=1), screenshot
    )

    assert note == ""  # no "couldn't be saved" message
    filename = f"bug-{report_id}.png"  # our own name, never the uploader's
    assert bot.channel.sent[0]["embed"].image.url == f"attachment://{filename}"
    row = await (
        await aconn.execute(
            "SELECT discord_channel_id, discord_message_id, filename, content_type, size_bytes "
            "FROM attachments WHERE report_id = %s",
            (report_id,),
        )
    ).fetchone()
    posted = bot.channel.sent[0]["file"].fp.getvalue()
    assert row == (10, 20, filename, "image/png", len(posted))


async def test_no_screenshot_records_nothing(aconn):
    report_id = await repo.create_report(aconn, 1, repo.NewReport(title="t", description="d", bug_type_id=1))
    bot = _FakeBot(aconn)
    note = await post_report_card(
        bot, report_id, repo.NewReport(title="t", description="d", bug_type_id=1), None
    )

    assert note == ""
    count = (
        await (
            await aconn.execute("SELECT count(*) FROM attachments WHERE report_id = %s", (report_id,))
        ).fetchone()
    )[0]
    assert count == 0


async def test_renamed_non_image_is_refused_at_upload():
    """A file renamed to .png (Discord reports image/png) but containing something else."""
    fake = _FakeScreenshot(data=b"MZ\x90\x00 this is really an exe", content_type="image/png")
    with pytest.raises(BadImage, match="isn't an image"):
        await clean_screenshot(fake)


async def test_obvious_non_image_is_refused_before_download():
    fake = _FakeScreenshot(content_type="video/mp4")
    fake.read = None  # would fail if called
    with pytest.raises(BadImage, match="must be an image"):
        await clean_screenshot(fake)


async def test_lost_screenshot_is_reported_when_posting_fails(aconn):
    report_id = await repo.create_report(aconn, 1, repo.NewReport(title="t", description="d", bug_type_id=1))
    bot = _FakeBot(aconn)

    async def broken_send(**kwargs):
        raise RuntimeError("discord is down")

    bot.channel.send = broken_send
    note = await post_report_card(
        bot, report_id, repo.NewReport(title="t", description="d"), (PNG_BYTES, "image/png")
    )
    assert note == SCREENSHOT_LOST


# --- report channel and backfill ----------------------------------------------------------


class _CardChannel:
    def __init__(self, channel_id):
        self.id = channel_id
        self.sent = []

    async def send(self, **kwargs):
        self.sent.append(kwargs)
        message = _FakeMessage()
        message.id = 100 + len(self.sent)
        return message


async def test_report_channel_can_be_set_and_changed(aconn):
    assert await repo.get_report_channel(aconn) is None
    await repo.set_report_channel(aconn, 5)
    await repo.set_report_channel(aconn, 6)
    assert await repo.get_report_channel(aconn) == 6


async def test_no_report_channel_keeps_report_for_backfill(aconn):
    bug = repo.NewReport(title="t", description="d", bug_type_id=1)
    report_id = await repo.create_report(aconn, 1, bug)
    bot = _FakeBot(aconn)
    bot.channel = None

    assert await post_report_card(bot, report_id, bug, None) == ""
    assert [c.report_id for c in await repo.reports_missing_card(aconn, 10)] == [report_id]


async def test_backfill_posts_only_what_is_missing_in_order(aconn):
    from feedback_pipeline.bot.__main__ import FeedbackBot

    ids = [
        await repo.create_report(aconn, 1, repo.NewReport(title=f"t{n}", description="d", bug_type_id=1))
        for n in range(3)
    ]
    await repo.add_attachment(aconn, ids[0], 77, 88, "bug.png", "image/png", 10)
    bot = FeedbackBot(database_url="postgresql://unused", guild_id=1)
    bot.pool = _FakePool(aconn)
    channel = _CardChannel(10)

    assert await bot.backfill(channel, limit=2) == (2, 1)
    assert await bot.backfill(channel, limit=2) == (1, 0)
    assert await bot.backfill(channel) == (0, 0)

    embeds = [sent["embed"] for sent in channel.sent]
    assert [e.title for e in embeds] == [f"Bug #{i}: t{n}" for n, i in enumerate(ids)]
    assert {f.name: f.value for f in embeds[0].fields}["Screenshot"].endswith("/channels/1/77/88)")
    assert embeds[0].timestamp is not None
    assert len(await repo.reports_missing_card(aconn, 11)) == 3  # a new channel starts empty


def test_a_missing_returned_row_is_an_error_not_a_crash_later():
    assert repo._returned_id((42,)) == 42
    with pytest.raises(RuntimeError, match="no row"):
        repo._returned_id(None)
