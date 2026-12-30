"""A staff card is one Discord embed, and Discord rejects an embed over 6,000 characters in total.

The longest report the database accepts (title 200, description 4,000, steps 2,000, expected and
actual 1,000 each) came to about 7,300, so posting it failed. These tests use those exact maximums.
"""

from __future__ import annotations

from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.staff import report_embed

EMBED_LIMIT = 6000  # Discord's cap on title + description + field names and values together


def _longest(text: str = "x", **overrides):
    fields = {
        "title": text * 200,
        "description": text * 4000,
        "bug_type_id": 1,
        "steps_to_reproduce": text * 2000,
        "expected_behavior": text * 1000,
        "actual_behavior": text * 1000,
    }
    return repo.NewReport(**{**fields, **overrides})


def test_the_longest_bug_report_fits_in_one_embed():
    embed = report_embed(1, _longest(), repo.ReferenceData())
    assert len(embed) <= EMBED_LIMIT


def test_escaping_cannot_push_a_long_report_over_the_limit():
    # Every * becomes two characters on the card, so this is the worst case after escaping.
    embed = report_embed(123456, _longest("*"), repo.ReferenceData())
    assert len(embed) <= EMBED_LIMIT


def test_the_bug_fields_stay_whole_and_the_description_gives_way():
    embed = report_embed(1, _longest(), repo.ReferenceData())
    long_fields = {
        f.name: f.value for f in embed.fields if f.name in ("Steps to reproduce", "Expected", "Actual")
    }
    assert len(long_fields["Steps to reproduce"]) == 1024  # Discord's own per-field cap, clipped as before
    assert len(long_fields["Expected"]) == 1000 and len(long_fields["Actual"]) == 1000
    assert 2000 <= len(embed.description) < 4000
    assert embed.description.endswith("…")


def test_a_report_that_already_fits_is_not_shortened():
    report = _longest(steps_to_reproduce=None, expected_behavior=None, actual_behavior=None)
    embed = report_embed(1, report, repo.ReferenceData())
    assert embed.description == "x" * 4000


def test_the_longest_suggestion_fits_in_one_embed():
    report = repo.NewReport(title="t" * 200, description="d" * 4000, kind="suggestion")
    embed = report_embed(1, report, repo.ReferenceData())
    assert len(embed) <= EMBED_LIMIT
    assert embed.description == "d" * 4000
