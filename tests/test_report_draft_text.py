"""The exact words and numbers of the /report draft: privacy notice, previews, labels and the built report."""

from __future__ import annotations

import asyncio

import pytest

from fakes import full_bug
from feedback_pipeline.bot import report_draft as rd
from feedback_pipeline.bot import repository as repo

# --- the start-screen subtext and the checklist note ------------------------------------------------------


def test_the_start_subtext_links_the_policy_and_the_license_in_two_paragraphs():
    first, second = rd.start_subtext().split("\n\n")
    assert first == f"-# Refer to our [privacy policy](<{rd.PRIVACY_URL}>) for how your data is handled."
    assert second == (
        f"-# Use of the bot means you agree to the terms of the privacy policy and "
        f"[licensing rules](<{rd.LICENSE_URL}>)."
    )


def test_the_links_point_at_the_public_repo_on_main():
    assert rd.PRIVACY_URL == "https://github.com/Rattlesss/SDAnalytics/blob/main/PRIVACY.md"
    assert rd.LICENSE_URL == "https://github.com/Rattlesss/SDAnalytics/blob/main/LICENSE-ADDENDUM.md"


def test_the_checklist_note_follows_the_idle_timeout(monkeypatch):
    assert rd.draft_note() == (
        "-# Submitting stores your Discord user ID with the report; "
        f"see the [privacy policy](<{rd.PRIVACY_URL}>).\n\n"
        "-# Your report is cancelled and deleted after 15 minutes of inactivity. "
        "Nothing, no report and no user info, is sent or stored until you press Submit."
    )
    monkeypatch.setattr(rd, "IDLE_TIMEOUT", 600)
    assert "after 10 minutes of inactivity" in rd.draft_note()


def test_the_expired_message_follows_the_idle_timeout():
    assert rd.EXPIRED.startswith(f"This draft expired after {rd.IDLE_TIMEOUT // 60} minutes")
    assert rd.EXPIRED == (
        "This draft expired after 15 minutes without activity, so it was deleted. "
        "Press a report button to start again."
    )


# --- previews and dropdown labels -------------------------------------------------------------------------


def test_clip_tidies_whitespace_into_one_line():
    assert rd.clip("  one\n two\t\tthree  ", 50) == "one two three"


def test_clip_keeps_text_up_to_the_limit_and_cuts_one_over_with_an_ellipsis():
    assert rd.clip("abcde", 5) == "abcde"
    assert rd.clip("abcdef", 5) == "abcd…"
    assert len(rd.clip("x" * 100, 10)) == 10


@pytest.mark.parametrize(
    "labels, expected",
    [
        (["Apple", "Mango", "Zebra"], "A-Z"),
        (["apple", "zebra"], "A-Z"),  # always capitals
        (["Bob", "Alice"], "B-A"),  # first and last on the page, not sorted
        (["Solo"], "S-S"),
        (["Alpha", "Omega", "Zulu"], "A-Z"),  # first letters, not second
        ([], ""),
    ],
)
def test_a_dropdown_page_is_labeled_with_its_first_and_last_initial(labels, expected):
    assert rd.page_range([(label, str(n)) for n, label in enumerate(labels)]) == expected


def test_the_other_choice_is_left_out_of_the_page_label():
    page = [("Apple", "1"), ("Zebra", "2"), (rd.UNLISTED_LABEL, rd.UNLISTED)]
    assert rd.page_range(page) == "A-Z"
    assert rd.page_range([(rd.UNLISTED_LABEL, rd.UNLISTED)]) == ""


# --- what is still needed, and the report that comes out --------------------------------------------------


def test_a_bugs_details_are_done_only_when_every_required_one_is_answered():
    draft = full_bug()
    assert draft.details_done()
    del draft.answers["platform_id"]
    assert not draft.details_done()
    assert not rd.ReportDraft(kind="bug").details_done()


def test_a_suggestion_needs_no_details():
    assert rd.ReportDraft(kind="suggestion").details_done()


def test_a_bug_report_carries_every_field():
    draft = full_bug()
    draft.expected, draft.actual = "it stays", "it explodes"
    draft.answers["location_id"] = 5
    assert draft.to_report() == repo.NewReport(
        title="Car explodes",
        description="It explodes",
        kind="bug",
        bug_type_id=1,
        system_id=2,
        platform_id=3,
        version_id=4,
        location_id=5,
        steps_to_reproduce="1. drive",
        expected_behavior="it stays",
        actual_behavior="it explodes",
    )


def test_a_suggestion_carries_only_what_applies_to_it():
    draft = rd.ReportDraft(
        kind="suggestion",
        title="More cars",
        description="Please",
        steps="ignored",
        expected="ignored",
        actual="ignored",
        answers={"system_id": 2, "location_id": 7, "bug_type_id": 1, "platform_id": 3},
    )
    assert draft.to_report() == repo.NewReport(
        title="More cars", description="Please", kind="suggestion", system_id=2, location_id=7
    )


@pytest.mark.parametrize("kind", ["bug", "suggestion"])
def test_a_missing_title_or_description_becomes_empty_text_not_none(kind):
    report = rd.ReportDraft(kind=kind).to_report()
    assert report.title == "" and report.description == ""


# --- the idle timer's bookkeeping -------------------------------------------------------------------------


async def test_cancelling_twice_or_before_starting_is_harmless():
    timer = rd.IdleTimer(lambda: asyncio.sleep(0))
    timer.cancel()
    timer.reset(10)
    timer.cancel()
    timer.cancel()


async def test_the_expiry_callback_may_cancel_and_restart_its_own_timer():
    fired = []

    async def on_expire():
        fired.append(len(fired))
        timer.cancel()  # already finished: must be a harmless no-op
        if len(fired) == 1:
            timer.reset(0.01)  # and restarting from inside must work

    timer = rd.IdleTimer(on_expire)
    timer.reset(0.01)
    await asyncio.sleep(0.15)
    assert fired == [0, 1]
