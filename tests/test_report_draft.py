"""The /report draft rules, dropdown paging and the idle timer. No Discord UI involved."""

from __future__ import annotations

import asyncio

from fakes import (
    full_bug,
    options,
)
from feedback_pipeline.bot import report_draft as rd


def test_bug_needs_a_description_and_five_details():
    draft = rd.ReportDraft(kind="bug")
    assert draft.missing() == [
        "a description",
        "what went wrong",
        "where in the game",
        "platform",
        "game version",
        "mods",
    ]
    assert not draft.ready
    assert full_bug().ready


def test_location_is_optional_and_other_counts_as_answered():
    draft = full_bug()
    assert "location" not in draft.missing()
    draft.answers["platform_id"] = None  # "Other / not listed"
    assert draft.ready and draft.to_report().platform_id is None


def test_suggestion_only_needs_a_description():
    draft = rd.ReportDraft(kind="suggestion")
    assert draft.missing() == ["a description"]
    draft.title, draft.description = "More cars", "Please"
    assert draft.ready


def test_switching_to_suggestion_drops_bug_only_fields():
    draft = full_bug()
    draft.answers["location_id"] = 7
    draft.kind = "suggestion"
    report = draft.to_report()
    assert report.kind == "suggestion"
    assert (report.system_id, report.location_id) == (2, 7)
    assert report.bug_type_id is report.platform_id is report.version_id is None
    assert report.steps_to_reproduce is None


def test_forget_clears_everything():
    draft = full_bug()
    draft.screenshot = (b"png", "image/png")
    draft.forget()
    assert draft == rd.ReportDraft()


def test_a_short_list_gets_an_other_choice_and_keeps_its_names_and_ids():
    choices = rd.dropdown_choices(options(["Apple", "Pear"]))
    assert choices == [("Apple", "1"), ("Pear", "2"), (rd.UNLISTED_LABEL, rd.UNLISTED)]


def test_a_list_with_its_own_other_entry_gets_no_extra():
    for name in ("Other", "other", " Other "):
        choices = rd.dropdown_choices(options(["Crash", name]))
        assert [value for _, value in choices] == ["1", "2"]


async def test_idle_timer_fires_once_after_inactivity():
    fired = []

    async def on_expire():
        fired.append(True)

    timer = rd.IdleTimer(on_expire)
    timer.reset(0.05)
    await asyncio.sleep(0.03)
    timer.reset(0.05)  # activity: pushes the deadline back
    await asyncio.sleep(0.03)
    assert fired == []
    await asyncio.sleep(0.05)
    assert fired == [True]


async def test_idle_timer_can_be_cancelled():
    fired = []

    async def on_expire():
        fired.append(True)

    timer = rd.IdleTimer(on_expire)
    timer.reset(0.02)
    timer.cancel()
    await asyncio.sleep(0.04)
    assert fired == []


def test_a_draft_holds_one_location_at_most():
    draft = full_bug()
    draft.answers["location_id"] = 3
    draft.answers["location_id"] = 11  # picking again replaces, never adds
    assert [k for k in draft.answers if "location" in k] == ["location_id"]
    assert draft.to_report().location_id == 11


def test_only_unsupported_choices_are_marked_and_the_mark_is_exact():
    from feedback_pipeline.bot import repository as repo

    choices = rd.dropdown_choices([repo.Option(1, "Windows"), repo.Option(2, "Linux", None, False)])
    assert choices[:2] == [("Windows", "1"), ("Linux [Unsupported]", "2")]


def test_a_yes_no_question_gets_no_other_choice():
    from feedback_pipeline.bot import repository as repo

    options = [repo.Option(1, "Yes"), repo.Option(0, "No")]
    assert rd.dropdown_choices(options, unlisted=False) == [("Yes", "1"), ("No", "0")]
    assert rd.dropdown_choices(options)[-1] == (rd.UNLISTED_LABEL, rd.UNLISTED)
