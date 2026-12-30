"""The /report draft rules, dropdown paging and the idle timer. No Discord UI involved."""

from __future__ import annotations

import asyncio

from fakes import (
    full_bug,
    options,
)
from feedback_pipeline.bot import report_draft as rd


def test_bug_needs_description_and_four_details():
    draft = rd.ReportDraft(kind="bug")
    assert draft.missing() == ["a description", "bug type", "part of the game", "platform", "game version"]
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


def test_short_list_gets_other_option_on_one_page():
    pages = rd.option_pages(options(["a", "b"]))
    assert pages == [[("A", "1"), ("B", "2"), (rd.UNLISTED_LABEL, rd.UNLISTED)]]


def test_list_with_its_own_other_entry_gets_no_extra():
    pages = rd.option_pages(options(["crash", "Other"]))
    assert [value for _, value in pages[0]] == ["1", "2"]


def test_long_list_is_split_into_pages_of_25_or_fewer():
    names = [f"{chr(65 + i % 26)}place{i}" for i in range(25)]  # 25 + "Other" = 26
    pages = rd.option_pages(options(sorted(names)))
    assert len(pages) == 2 and all(len(p) <= rd.SELECT_LIMIT for p in pages)
    assert sum(len(p) for p in pages) == 26
    assert pages[-1][-1] == (rd.UNLISTED_LABEL, rd.UNLISTED)
    assert rd.page_range(pages[0]).startswith("A-")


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


def test_labels_are_tidied_but_values_stay_the_ids():
    pages = rd.option_pages(options(["ui", "linux [unspported]", "Steamdeck"]))
    assert pages[0][:3] == [("UI", "1"), ("Linux [Unsupported]", "2"), ("Steam Deck", "3")]


def test_a_stored_other_entry_is_still_recognized_after_tidying():
    pages = rd.option_pages(options(["crash", "other"]))
    assert pages == [[("Crash", "1"), ("Other", "2")]]


def test_hidden_names_are_left_out_but_others_keep_their_ids():
    pages = rd.option_pages(
        options(["Ellwood", "Longdown Valley", "Oil Rig"]), frozenset({"longdown valley"})
    )
    assert pages[0][:2] == [("Ellwood", "1"), ("Oil Rig", "3")]
    assert all("Valley" not in label for label, _ in pages[0])


SEEDED_LOCATIONS = [
    "Crashed Ship Safe Zone", "Creek Prison", "Ellwood", "FOB Bravo", "Gladewater",
    "Gladewater Military Camp", "Grain Valley", "Laboratory 1", "Laboratory 2", "Lawrence Creek",
    "Longdown Port", "Longdown Valley", "Lower Bottom", "New Richland", "Oil Rig",
    "Pacific Palm Mall", "Private Bunker", "Redacted Area", "Scavenger Safe Zone",
    "The Aurora Astrophysical Observatory", "The Valley Safe Zone", "Tropical Shell Hotel",
    "Valley Airfield", "West Grove", "Whitewood",
]  # fmt: skip


def location_field() -> rd.DetailField:
    return next(d for d in rd.DETAILS if d.column == "location_id")


def test_the_real_location_list_fits_one_dropdown_without_longdown_valley():
    pages = rd.option_pages(options(SEEDED_LOCATIONS), location_field().hidden)
    assert len(pages) == 1 and len(pages[0]) == 25
    labels = [label for label, _ in pages[0]]
    assert "Longdown Valley" not in labels and "Longdown Port" in labels
    assert labels[-1] == rd.UNLISTED_LABEL
    assert [label for label in labels if label != rd.UNLISTED_LABEL] == [
        n for n in SEEDED_LOCATIONS if n != "Longdown Valley"
    ]


def test_page_values_never_repeat_across_pages():
    pages = rd.option_pages(options([f"Place {i:02}" for i in range(40)]))
    values = [value for page in pages for _, value in page]
    assert len(pages) == 2 and len(values) == len(set(values))


def test_a_draft_holds_one_location_at_most():
    draft = full_bug()
    draft.answers["location_id"] = 3
    draft.answers["location_id"] = 11  # picking again replaces, never adds
    assert [k for k in draft.answers if "location" in k] == ["location_id"]
    assert draft.to_report().location_id == 11
