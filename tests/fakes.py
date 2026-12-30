"""Small stand-ins for Discord and the database, shared by the /report tests."""

from __future__ import annotations

import asyncio
import io
from contextlib import asynccontextmanager

import discord
from PIL import Image

from feedback_pipeline.bot import report_draft as rd
from feedback_pipeline.bot import repository as repo


@asynccontextmanager
async def as_admin(conn):
    """Look at the data as a person with full access would. The bot's own role can't read the `bugs`
    and `suggestions` views, on purpose, so tests that check results through them step out of it here."""
    await conn.execute("RESET ROLE")
    try:
        yield conn
    finally:
        await conn.execute("SET ROLE bot_rw")


class FakeResponse:
    def __init__(self, interaction):
        self.interaction = interaction
        self.done = False

    def is_done(self):
        return self.done

    async def defer(self, **kwargs):
        self.done = True

    async def edit_message(self, **kwargs):
        self.done = True
        self.interaction.edits.append(kwargs)

    async def send_modal(self, modal):
        self.done = True
        self.interaction.modals.append(modal)

    async def send_message(self, *args, **kwargs):
        self.done = True
        self.interaction.messages.append((args, kwargs))


class FakeInteraction:
    def __init__(self):
        self.edits, self.modals, self.messages = [], [], []
        self.response = FakeResponse(self)

    async def edit_original_response(self, **kwargs):
        self.edits.append(kwargs)


class FakePool:
    def __init__(self, conn):
        self.conn = conn

    def connection(self):
        @asynccontextmanager
        async def _cm():
            yield self.conn

        return _cm()


class FakeChannel:
    id = 10

    def __init__(self):
        self.sent = []

    async def send(self, **kwargs):
        self.sent.append(kwargs)
        return type("M", (), {"id": 20 + len(self.sent), "channel": self})()


class FakeBot:
    def __init__(self, conn=None, ref=None):
        self.pool = FakePool(conn)
        self.ref = ref or repo.ReferenceData()
        self.posting = asyncio.Lock()
        self.channel = FakeChannel()
        self.report_panels = {}
        self.last_submit = {}

    async def report_channel(self):
        return self.channel


def options(names):
    return [repo.Option(i, n) for i, n in enumerate(names, 1)]


def full_bug() -> rd.ReportDraft:
    return rd.ReportDraft(
        kind="bug",
        title="Car explodes",
        description="It explodes",
        steps="1. drive",
        answers={"bug_type_id": 1, "system_id": 2, "platform_id": 3, "version_id": 4, "used_mods": 1},
    )


def make_ref(locations=25):
    places = [
        repo.Option(i, f"{chr(65 + i % 26)} town {i}", ("civilian", "military", "survivor")[i % 3])
        for i in range(1, locations + 1)
    ]
    return repo.ReferenceData(
        bug_types=options(["Crash or freeze", "Visual glitch", "Other"]),
        systems=options([f"System {i}" for i in range(14)]),
        platforms=[repo.Option(1, "Windows"), repo.Option(2, "Linux", None, False), repo.Option(3, "Other")],
        versions=options(["0.8.0c", "0.8.0b"]),
        locations=repo.sorted_options(places),
    )


def selects(panel):
    return [i for i in panel.walk_children() if isinstance(i, discord.ui.Select)]


def png_bytes(size=(8, 8), color="red") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, "PNG")
    return buffer.getvalue()


class FakeUpload:
    """Stands in for a discord.Attachment from the file-upload field."""

    def __init__(self, data, content_type="image/png"):
        self.data, self.content_type, self.size = data, content_type, len(data)

    async def read(self):
        return self.data


def buttons(panel):
    return {i.label: i for i in panel.walk_children() if isinstance(i, discord.ui.Button)}


def card_text(view: discord.ui.LayoutView) -> str:
    """Every line of text on a staff card, as one string."""
    return "\n".join(i.content for i in view.walk_children() if isinstance(i, discord.ui.TextDisplay))


def card_images(view: discord.ui.LayoutView) -> list[str]:
    """The addresses of the pictures shown on a staff card (full-size or thumbnail)."""
    found = []
    for item in view.walk_children():
        if isinstance(item, discord.ui.MediaGallery):
            found += [str(i.media.url) for i in item.items]
        elif isinstance(item, discord.ui.Thumbnail):
            found.append(str(item.media.url))
    return found


def card_buttons(view: discord.ui.LayoutView) -> list[str]:
    """The ids of the buttons on a staff card."""
    return [
        item.custom_id
        for item in view.walk_children()
        if isinstance(item, discord.ui.Button | discord.ui.DynamicItem) and item.custom_id
    ]
