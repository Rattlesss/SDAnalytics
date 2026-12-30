"""The pop-up forms: description forms and the screenshot upload."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from fakes import (
    FakeBot,
    FakeInteraction,
    FakeUpload,
    make_ref,
    png_bytes,
)
from feedback_pipeline.bot import report_draft as rd
from feedback_pipeline.bot import report_forms as rf
from feedback_pipeline.bot import report_panel as rp


async def test_form_submitted_after_expiry_gives_the_text_back():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="suggestion"))
    modal = rf.SuggestionDescriptionModal(panel)
    modal.title_input._value = "More cars"
    modal.idea_input._value = "Please add more cars"
    await panel.expire()
    interaction = FakeInteraction()
    await modal.on_submit(interaction)
    ((args, kwargs),) = interaction.messages
    assert "Please add more cars" in args[0] and kwargs["ephemeral"]


async def test_bug_form_fills_the_draft_and_blank_optionals_become_none():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    modal = rf.BugDescriptionModal(panel)
    modal.inputs["title"]._value, modal.inputs["description"]._value = " Car ", "It explodes"
    interaction = FakeInteraction()
    await modal.on_submit(interaction)
    d = panel.draft
    assert (d.title, d.description) == ("Car", "It explodes")
    assert "Car" in str(interaction.edits[-1]["view"].to_components())  # shown back on the panel
    panel.timer.cancel()


async def test_the_extra_detail_form_fills_the_optional_parts_and_blanks_become_none():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    modal = rf.BugExtraModal(panel)
    for name, value in {"steps": "  ", "expected": "", "actual": " x "}.items():
        modal.inputs[name]._value = value
    interaction = FakeInteraction()
    await modal.on_submit(interaction)
    assert (panel.draft.steps, panel.draft.expected, panel.draft.actual) == (None, None, "x")
    assert interaction.edits  # the panel was redrawn
    panel.timer.cancel()


async def test_extra_detail_text_is_given_back_if_the_draft_expired():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    modal = rf.BugExtraModal(panel)
    modal.inputs["steps"]._value = "1. drive"
    assert modal.typed_text() == "1. drive"
    await panel.expire()
    interaction = FakeInteraction()
    await modal.on_submit(interaction)
    assert "1. drive" in interaction.messages[0][0][0]


def test_both_bug_forms_open_with_a_short_note_and_stay_within_discords_five_items():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    for modal in (rf.BugDescriptionModal(panel), rf.BugExtraModal(panel)):
        assert isinstance(modal.children[0], rp.discord.ui.TextDisplay)
        assert len(modal.children) <= 5
        assert not [c for c in modal.children if getattr(c, "description", None) == "Optional"]
    assert rf.BugExtraModal(panel).title == "More detail (optional)"
    panel.timer.cancel()


async def test_suggestion_form_fills_the_draft():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="suggestion"))
    modal = rf.SuggestionDescriptionModal(panel)
    modal.title_input._value, modal.idea_input._value = "More cars", "Please add more cars"
    await modal.on_submit(FakeInteraction())
    assert (panel.draft.title, panel.draft.description) == ("More cars", "Please add more cars")
    panel.timer.cancel()


async def test_form_text_is_given_back_for_the_bug_form_too():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    modal = rf.BugDescriptionModal(panel)
    modal.inputs["title"]._value, modal.inputs["description"]._value = "T", "D"
    assert modal.typed_text() == "T\n\nD"
    await panel.expire()
    interaction = FakeInteraction()
    await modal.on_submit(interaction)
    assert "D" in interaction.messages[0][0][0]


async def test_screenshot_upload_is_cleaned_and_shown(monkeypatch):
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    modal = rf.ScreenshotModal(panel)
    exif = Image.Exif()
    exif[0x0110] = "SecretPhone"
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(buffer, "JPEG", exif=exif)
    modal.upload._values = [FakeUpload(buffer.getvalue(), "image/jpeg")]
    interaction = FakeInteraction()
    await modal.on_submit(interaction)

    data, image_type = panel.draft.screenshot
    assert image_type == "image/jpeg" and b"SecretPhone" not in data
    assert interaction.edits[-1]["attachments"][0].filename == "screenshot.jpg"
    assert "Hidden data has been removed" in str(interaction.edits[-1]["view"].to_components())
    panel.timer.cancel()


@pytest.mark.parametrize(
    "upload",
    [
        FakeUpload(b"MZ\x90\x00 an exe renamed to png"),
        FakeUpload(b"hello", "video/mp4"),
        FakeUpload(b""),
    ],
)
async def test_bad_screenshot_is_refused_with_a_message_and_nothing_kept(upload):
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    modal = rf.ScreenshotModal(panel)
    modal.upload._values = [upload]
    interaction = FakeInteraction()
    await modal.on_submit(interaction)
    assert panel.draft.screenshot is None
    assert "wasn't added" in str(interaction.edits[-1]["view"].to_components())
    panel.timer.cancel()


async def test_unexpected_screenshot_error_is_reported_not_raised(monkeypatch):
    async def boom(attachment):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(rf, "clean_screenshot", boom)
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    modal = rf.ScreenshotModal(panel)
    modal.upload._values = [FakeUpload(png_bytes())]
    interaction = FakeInteraction()
    await modal.on_submit(interaction)
    assert panel.draft.screenshot is None
    assert "couldn't be read" in str(interaction.edits[-1]["view"].to_components())
    panel.timer.cancel()


async def test_empty_upload_just_redraws():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    modal = rf.ScreenshotModal(panel)
    modal.upload._values = []
    interaction = FakeInteraction()
    await modal.on_submit(interaction)
    assert interaction.edits and panel.draft.screenshot is None
    panel.timer.cancel()


def test_the_form_limits_are_modest_and_within_what_the_database_accepts():
    # Short on purpose: it keeps cards roomy. The database allows more (title 200, description 4,000,
    # steps 2,000, expected and actual 1,000), so nothing already saved is affected.
    assert (rd.TITLE_MAX, rd.DESCRIPTION_MAX, rd.STEPS_MAX, rd.EXPECTED_MAX, rd.ACTUAL_MAX) == (
        100,
        1500,
        700,
        400,
        400,
    )


def test_the_bug_form_enforces_the_limits():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    modal = rf.BugDescriptionModal(panel)
    extra = rf.BugExtraModal(panel)
    assert {name: i.max_length for name, i in {**modal.inputs, **extra.inputs}.items()} == {
        "title": rd.TITLE_MAX,
        "description": rd.DESCRIPTION_MAX,
        "steps": rd.STEPS_MAX,
        "expected": rd.EXPECTED_MAX,
        "actual": rd.ACTUAL_MAX,
    }
    assert not [i for i in extra.inputs.values() if i.required]


def test_the_suggestion_form_enforces_the_limits():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="suggestion"))
    modal = rf.SuggestionDescriptionModal(panel)
    assert modal.title_input.max_length == rd.TITLE_MAX
    assert modal.idea_input.max_length == rd.DESCRIPTION_MAX
