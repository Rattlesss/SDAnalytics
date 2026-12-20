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
    assert pages == [[("a", "1"), ("b", "2"), (rd.UNLISTED_LABEL, rd.UNLISTED)]]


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


async def test_privacy_notice_without_an_email_points_to_staff(monkeypatch):
    monkeypatch.delenv("PRIVACY_CONTACT_EMAIL", raising=False)
    assert "ask a staff member" in rd.privacy_notice()
