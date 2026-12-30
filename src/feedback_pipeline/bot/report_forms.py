"""The pop-up forms (modals) opened from the /report panel.

Each form edits the panel's draft and then redraws the panel. If the draft has
already expired by the time the form is submitted, the text is sent back to the
person so it isn't lost.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord

from .cards import clean_screenshot
from .images import BadImage
from .report_draft import (
    ACTUAL_MAX,
    DESCRIPTION_MAX,
    EXPECTED_MAX,
    EXPIRED,
    FORM_TIMEOUT,
    STEPS_MAX,
    TITLE_MAX,
)
from .validation import blank_to_none

if TYPE_CHECKING:
    from .report_panel import ReportPanel

log = logging.getLogger("feedback_bot")


class _PanelModal(discord.ui.Modal):
    def __init__(self, panel: ReportPanel, title: str):
        super().__init__(title=title, timeout=FORM_TIMEOUT)
        self.panel = panel

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if self.panel.state != "active":
            # The draft is gone; give their text back so it isn't lost.
            await interaction.response.send_message(
                f"{EXPIRED}\n\nHere's what you wrote, so you can copy it:\n{self.typed_text()}"[:2000],
                ephemeral=True,
            )
            return
        self.panel.touch(interaction)
        await self.apply(interaction)

    def typed_text(self) -> str:
        return ""

    async def apply(self, interaction: discord.Interaction) -> None:
        raise NotImplementedError

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:  # type: ignore[override]  # discord.py's base signature differs between View and Modal
        log.exception("report form error", exc_info=error)
        send = (
            interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
        )
        await send("Sorry, something went wrong. Please try again.", ephemeral=True)


def _text_field(
    label: str,
    description: str | None,
    *,
    default: str | None,
    max_length: int,
    paragraph: bool = True,
    required: bool = False,
    placeholder: str | None = None,
) -> tuple[discord.ui.Label, discord.ui.TextInput]:
    text_input: discord.ui.TextInput = discord.ui.TextInput(
        style=discord.TextStyle.paragraph if paragraph else discord.TextStyle.short,
        default=default,
        max_length=max_length,
        required=required,
        placeholder=placeholder,
    )
    return discord.ui.Label(text=label, description=description, component=text_input), text_input


class _FieldsModal(_PanelModal):
    """A form of text fields that each fill one part of the draft, under a short note."""

    def __init__(self, panel: ReportPanel, title: str, note: str, fields):
        super().__init__(panel, title)
        self.add_item(discord.ui.TextDisplay(note))
        self.inputs: dict[str, discord.ui.TextInput] = {}
        for name, (label, text_input) in fields:
            self.add_item(label)
            self.inputs[name] = text_input

    def typed_text(self) -> str:
        return "\n\n".join(i.value for i in self.inputs.values() if i.value and i.value.strip())

    async def apply(self, interaction: discord.Interaction) -> None:
        for name, text_input in self.inputs.items():
            setattr(self.panel.draft, name, blank_to_none(text_input.value))
        await self.panel.refresh(interaction)


class BugDescriptionModal(_FieldsModal):
    """The two required parts. The optional ones have their own form, so neither needs scrolling."""

    def __init__(self, panel: ReportPanel):
        d = panel.draft
        super().__init__(
            panel,
            "Describe the bug",
            "### The basics\nKeep it short and clear. You can add steps and more detail afterward.",
            (
                (
                    "title",
                    _text_field(
                        "Title",
                        "A short summary",
                        default=d.title,
                        max_length=TITLE_MAX,
                        paragraph=False,
                        required=True,
                    ),
                ),
                (
                    "description",
                    _text_field(
                        "What happened?",
                        "Say what went wrong",
                        default=d.description,
                        max_length=DESCRIPTION_MAX,
                        required=True,
                    ),
                ),
            ),
        )


class BugExtraModal(_FieldsModal):
    """Everything that helps us reproduce it, none of it required."""

    def __init__(self, panel: ReportPanel):
        d = panel.draft
        super().__init__(
            panel,
            "More detail (optional)",
            "### Optional detail\nThe more exact you are, the faster it gets fixed. Skip anything you like.",
            (
                (
                    "steps",
                    _text_field(
                        "Steps to reproduce",
                        None,
                        default=d.steps,
                        max_length=STEPS_MAX,
                        placeholder="1. Go to...\n2. Do...\n3. See...",
                    ),
                ),
                (
                    "expected",
                    _text_field(
                        "What did you expect?",
                        None,
                        default=d.expected,
                        max_length=EXPECTED_MAX,
                        placeholder="What should have happened",
                    ),
                ),
                (
                    "actual",
                    _text_field(
                        "What happened instead?",
                        None,
                        default=d.actual,
                        max_length=ACTUAL_MAX,
                        placeholder="What actually happened",
                    ),
                ),
            ),
        )


class SuggestionDescriptionModal(_PanelModal):
    def __init__(self, panel: ReportPanel):
        super().__init__(panel, "Describe your idea")
        d = panel.draft
        title_label, self.title_input = _text_field(
            "Title", "A short summary", default=d.title, max_length=TITLE_MAX, paragraph=False, required=True
        )
        idea_label, self.idea_input = _text_field(
            "Your idea",
            "What should change, and why would it help?",
            default=d.description,
            max_length=DESCRIPTION_MAX,
            required=True,
        )
        self.add_item(title_label)
        self.add_item(idea_label)

    def typed_text(self) -> str:
        return "\n\n".join(v for v in (self.title_input.value, self.idea_input.value) if v)

    async def apply(self, interaction: discord.Interaction) -> None:
        self.panel.draft.title = blank_to_none(self.title_input.value)
        self.panel.draft.description = blank_to_none(self.idea_input.value)
        await self.panel.refresh(interaction)


class ScreenshotModal(_PanelModal):
    def __init__(self, panel: ReportPanel):
        super().__init__(panel, "Add a screenshot")
        self.upload: discord.ui.FileUpload = discord.ui.FileUpload(max_values=1, required=True)
        self.add_item(
            discord.ui.Label(
                text="Screenshot",
                description="One image up to 8 MB: PNG, JPEG, WebP, HEIC, AVIF, GIF, or BMP.",
                component=self.upload,
            )
        )

    async def apply(self, interaction: discord.Interaction) -> None:
        panel = self.panel
        if not self.upload.values:
            await panel.refresh(interaction)
            return
        await interaction.response.defer()  # cleaning a big picture can take a few seconds
        try:
            panel.draft.screenshot = await clean_screenshot(self.upload.values[0])
        except BadImage as problem:
            log.info("screenshot rejected: %s", problem)
            panel.notice = f"{problem} It wasn't added."
        except Exception:
            log.exception("reading screenshot failed")
            panel.notice = "That screenshot couldn't be read. Please try another image."
        panel.render()
        panel.notice = None
        file = panel.screenshot_file()
        await interaction.edit_original_response(view=panel, attachments=[file] if file else [])
