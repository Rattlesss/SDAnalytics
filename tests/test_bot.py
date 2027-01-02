"""Bot tests that run without Discord: validation, embeds, command wiring, and the
database layer (against the throwaway migrated database)."""

from __future__ import annotations

import asyncio
import io

import pytest
from PIL import Image

from fakes import as_admin, card_buttons, card_images, card_text
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.cards import SCREENSHOT_LOST, clean_screenshot, post_report_card
from feedback_pipeline.bot.images import BadImage
from feedback_pipeline.bot.staff import report_card
from feedback_pipeline.bot.validation import blank_to_none, check_image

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


# --- staff card -------------------------------------------------------------------------


def test_card_has_details_and_no_reporter_identity():
    ref = repo.ReferenceData(
        bug_types=[repo.Option(1, "Crash or freeze")], systems=[repo.Option(2, "Vehicles")]
    )
    bug = repo.NewReport(
        title="Car explodes",
        description="It explodes",
        bug_type_id=1,
        system_id=2,
        steps_to_reproduce="1. drive",
    )
    view = report_card(42, bug, ref, "shot.png")
    text = card_text(view)

    assert "-# 🐞 Bug #42\n## Car explodes" in text
    assert (
        "**Type** · Crash or freeze" in text
        and "**System** · Vehicles" in text
        and "**Location** · —" in text
    )
    assert "### Steps to reproduce\n1. drive" in text
    assert "### Expected\n—" in text
    assert card_images(view) == ["attachment://shot.png"]
    assert "reporter" not in text.lower() and "user" not in text.lower()


# --- command wiring -----------------------------------------------------------------------


def test_report_command_replaces_bug():
    from feedback_pipeline.bot.__main__ import FeedbackBot, register_commands

    bot = FeedbackBot(database_url="postgresql://unused", guild_id=1)
    register_commands(bot)
    assert bot.tree.get_command("bug") is None
    assert bot.tree.get_command("report").parameters == []  # everything happens in the panel


# --- database layer -----------------------------------------------------------------------


async def test_reference_data_loads_seeds(aconn):
    ref = await repo.load_reference_data(aconn)
    assert len(ref.systems) == 11 and len(ref.locations) == 43
    assert [v.name for v in ref.versions] == ["0.8.0c", "0.8.0b", "0.8.0"]  # offered only, newest first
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

    async with as_admin(aconn):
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


async def test_screenshot_is_recorded_when_shown_in_the_card(aconn):
    report_id = await repo.create_report(aconn, 1, repo.NewReport(title="t", description="d", bug_type_id=1))
    bot = _FakeBot(aconn)
    screenshot = await clean_screenshot(_FakeScreenshot())

    note = await post_report_card(
        bot, report_id, repo.NewReport(title="t", description="d", bug_type_id=1), screenshot
    )

    assert note == ""  # no "couldn't be saved" message
    filename = f"bug-{report_id}.png"  # our own name, never the uploader's
    assert card_images(bot.channel.sent[0]["view"]) == [f"attachment://{filename}"]
    assert bot.channel.sent[0]["allowed_mentions"].everyone is False  # player text can never ping
    # posted short, openable, and waiting for staff to approve or deny it
    assert card_buttons(bot.channel.sent[0]["view"]) == [
        f"card:open:{report_id}",
        f"card:approve:{report_id}",
        f"card:deny:{report_id}",
    ]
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

    cards = [card_text(sent["view"]) for sent in channel.sent]
    assert [t.splitlines()[:2] for t in cards] == [[f"-# 🐞 Bug #{i}", f"## t{n}"] for n, i in enumerate(ids)]
    assert "[Screenshot in the original post](https://discord.com/channels/1/77/88)" in cards[0]
    assert "-# Reported <t:" in cards[0]
    assert all(sent["allowed_mentions"].everyone is False for sent in channel.sent)
    assert [card_buttons(sent["view"]) for sent in channel.sent] == [
        [f"card:open:{i}", f"card:approve:{i}", f"card:deny:{i}"] for i in ids
    ]
    assert len(await repo.reports_missing_card(aconn, 11)) == 3  # a new channel starts empty


def test_a_missing_returned_row_is_an_error_not_a_crash_later():
    assert repo._returned_id((42,)) == 42
    with pytest.raises(RuntimeError, match="no row"):
        repo._returned_id(None)
