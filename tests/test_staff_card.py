"""The card staff see in the report channel: sections, tidy names, placeholders, and Discord's limits."""

from __future__ import annotations

from datetime import UTC, datetime

import discord

from fakes import card_images, card_text
from feedback_pipeline.bot import report_draft as rd
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.staff import FACT_CLIP, PREVIEW_CLIP, TEXT_LIMIT, report_card

GAP = "\u2003·\u2003"  # an em space either side of the dot: the facts are spread out, not smushed

REF = repo.ReferenceData(
    bug_types=[repo.Option(1, "progression")],
    systems=[repo.Option(2, "enemies & ai")],
    locations=[repo.Option(3, "the aurora astrophysical observatory")],
    platforms=[repo.Option(4, "steamdeck")],
    versions=[repo.Option(5, "0.8.0b")],
)


def _bug(**fields):
    base = {
        "title": "Bitten by a zombie",
        "description": "I got bit",
        "bug_type_id": 1,
        "system_id": 2,
        "location_id": 3,
        "platform_id": 4,
        "version_id": 5,
        "steps_to_reproduce": "1. Walk",
        "expected_behavior": "No bite",
        "actual_behavior": "Bite",
    }
    return repo.NewReport(**{**base, **fields})


def _longest(text: str = "x", **overrides):
    """The longest report the database accepts, not just the longest the forms allow."""
    fields = {
        "title": text * 200,
        "description": text * 4000,
        "steps_to_reproduce": text * 2000,
        "expected_behavior": text * 1000,
        "actual_behavior": text * 1000,
    }
    return _bug(**{**fields, **overrides})


def _headings(view) -> list[str]:
    return [line[4:] for line in card_text(view).splitlines() if line.startswith("### ")]


def _separators(view) -> int:
    return sum(isinstance(i, discord.ui.Separator) for i in view.walk_children())


# --- what is on the card ----------------------------------------------------------------------


def test_a_bug_card_is_a_report_with_one_section_per_part():
    view = report_card(5, _bug(), REF)
    assert _headings(view) == ["Details", "Description", "Steps to reproduce", "Expected", "Actual"]


def test_every_section_is_set_apart_by_a_separator():
    view = report_card(5, _bug(), REF)
    sections = 1 + len(_headings(view))  # the title block, then each section
    assert _separators(view) == sections - 1


def test_the_title_block_names_the_kind_and_number():
    text = card_text(report_card(5, _bug(), REF))
    assert text.startswith("-# 🐞 Bug #5\n## Bitten by a zombie")


def test_names_read_like_the_dropdowns_not_like_the_database():
    text = card_text(report_card(5, _bug(), REF))
    for line in (
        "**Type** · Progression",
        "**System** · Enemies & AI",
        "**Platform** · Steam Deck",
        "**Version** · 0.8.0b",
        "**Location** · The Aurora Astrophysical Observatory",
    ):
        assert line in text


def test_the_details_block_is_exactly_one_line_per_fact():
    text = card_text(report_card(5, _bug(), REF))
    assert (
        "### Details\n"
        "**Type** · Progression\n"
        "**System** · Enemies & AI\n"
        "**Platform** · Steam Deck\n"
        "**Version** · 0.8.0b\n"
        "**Location** · The Aurora Astrophysical Observatory\n"
    ) in text + "\n"
    suggestion = repo.NewReport(title="t", description="d", kind="suggestion", system_id=2)
    assert (
        "### Details\n**System** · Enemies & AI\n**Location** · —\n"
        in card_text(report_card(1, suggestion, REF)) + "\n"
    )


def test_a_part_left_empty_shows_a_dash_and_is_never_hidden():
    bare = repo.NewReport(title="t", description="d", bug_type_id=1)
    text = card_text(report_card(5, bare, REF))
    assert "**System** · —" in text and "**Location** · —" in text
    for heading in ("Steps to reproduce", "Expected", "Actual"):
        assert f"### {heading}\n—" in text


def test_a_suggestion_has_its_own_sections_and_no_bug_only_parts():
    suggestion = repo.NewReport(title="More cars", description="Please", kind="suggestion", system_id=2)
    view = report_card(2, suggestion, REF)
    assert _headings(view) == ["Details", "Idea"]
    text = card_text(view)
    assert text.startswith("-# 💡 Suggestion #2\n## More cars")
    assert "**Type**" not in text and "**Platform**" not in text


def test_the_side_stripe_tells_a_bug_from_a_suggestion():
    bug = report_card(1, _bug(), REF)
    idea = report_card(2, repo.NewReport(title="t", description="d", kind="suggestion"), REF)
    assert next(iter(bug.children)).accent_color == discord.Color.red()
    assert next(iter(idea.children)).accent_color == discord.Color.gold()


def test_a_screenshot_is_shown_under_its_own_section():
    view = report_card(5, _bug(), REF, "bug-5.png")
    assert card_images(view) == ["attachment://bug-5.png"]
    assert _headings(view)[-1] == "Screenshot"
    assert card_images(report_card(5, _bug(), REF)) == []


def test_a_late_card_says_when_it_was_reported_and_links_the_screenshot():
    when = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    link = "https://discord.com/channels/1/77/88"
    text = card_text(report_card(5, _bug(), REF, reported_at=when, screenshot_link=link))
    assert f"-# Reported <t:{int(when.timestamp())}:f>\n[Screenshot in the original post]({link})" in text
    assert "-# Reported" not in card_text(report_card(5, _bug(), REF, screenshot_link=link))
    assert "[Screenshot in the original post]" not in card_text(report_card(5, _bug(), REF, reported_at=when))


def test_there_is_no_reporter_identity_on_the_card():
    view = report_card(5, _bug(), REF, "bug-5.png")
    assert "4242" not in card_text(view)  # the id never reaches the card code at all
    assert "@" not in card_text(view).replace("@everyone", "")


# --- Discord's limits -------------------------------------------------------------------------


def test_the_longest_report_fits_the_text_limit():
    for text in ("x", "*"):  # a * becomes two characters once escaped: the worst case
        view = report_card(123456, _longest(text), REF, "bug-123456.png")
        assert view.content_length() <= TEXT_LIMIT


def test_a_late_card_still_fits_even_for_the_longest_report():
    when = datetime(2026, 12, 1, tzinfo=UTC)
    link = "https://discord.com/channels/123456789012345678/123456789012345678/123456789012345678"
    view = report_card(1, _longest("*"), REF, "x.png", reported_at=when, screenshot_link=link)
    assert view.content_length() <= TEXT_LIMIT


def test_a_report_at_the_form_limits_is_shown_whole():
    report = _bug(
        title="t" * rd.TITLE_MAX,
        description="d" * rd.DESCRIPTION_MAX,
        steps_to_reproduce="s" * rd.STEPS_MAX,
        expected_behavior="e" * rd.EXPECTED_MAX,
        actual_behavior="a" * rd.ACTUAL_MAX,
    )
    text = card_text(report_card(123456, report, REF, "bug-123456.png"))
    assert "…" not in text
    assert "d" * rd.DESCRIPTION_MAX in text


def test_the_written_parts_stay_and_the_description_gives_way():
    text = card_text(report_card(1, _longest(), REF))
    assert "### Steps to reproduce\n" + "x" * 699 + "…" in text  # clipped to its own cap, as always
    description = text.split("### Description\n")[1].split("\n### Steps")[0]
    assert 200 <= len(description) < 4000
    assert description.endswith("…")


# --- the short card ---------------------------------------------------------------------------


def test_the_short_card_shows_the_four_facts_and_a_preview_not_the_whole_report():
    text = card_text(report_card(5, _bug(), REF, expanded=False))
    assert text.startswith("-# 🐞 Bug #5\n## Bitten by a zombie")
    rows = f"**Type** Progression{GAP}**System** Enemies & AI\n**Platform** Steam Deck{GAP}**Version** 0.8.0b"
    assert rows in text  # two facts a line: a 2x2 grid that fits a phone as well as a desktop
    assert "I got bit" in text
    for left_out in ("Location", "### ", "Steps to reproduce", "Expected", "Actual", "No bite"):
        assert left_out not in text


def test_a_suggestion_short_card_shows_only_its_system():
    suggestion = repo.NewReport(title="More cars", description="Please", kind="suggestion", system_id=2)
    text = card_text(report_card(2, suggestion, REF, expanded=False))
    assert text.splitlines()[2] == "**System** Enemies & AI" and "**Type**" not in text


def test_a_missing_fact_shows_a_dash_on_the_short_card_too():
    bare = repo.NewReport(title="t", description="d", bug_type_id=1)
    text = card_text(report_card(5, bare, REF, expanded=False))
    assert f"**Type** Progression{GAP}**System** —\n**Platform** —{GAP}**Version** —" in text


def test_the_preview_is_one_short_paragraph_however_the_report_is_written():
    wall = _bug(description="*" * 1500)
    spaced = _bug(description="first line\n\n\nsecond   line\n" + "word " * 200)
    for report in (wall, spaced):
        text = card_text(report_card(5, report, REF, expanded=False))
        preview = text.split("\n")[-1]
        assert len(preview) <= PREVIEW_CLIP and preview.endswith("…")
        assert "\n\n" not in text
    assert "first line second line word" in card_text(report_card(5, spaced, REF, expanded=False))


def test_a_short_description_is_previewed_whole():
    text = card_text(report_card(5, _bug(description="Just this."), REF, expanded=False))
    assert text.endswith("Just this.") and "…" not in text


def test_the_preview_is_the_description_not_a_placeholder():
    text = card_text(report_card(5, _bug(description="Zombies sprint now."), REF, expanded=False))
    assert text.endswith("Zombies sprint now.") and "XXXX" not in text


def test_the_screenshot_is_a_thumbnail_on_the_short_card_and_absent_without_one():
    with_picture = report_card(5, _bug(), REF, "bug-5.png", expanded=False)
    assert card_images(with_picture) == ["attachment://bug-5.png"]
    assert "I got bit" in card_text(with_picture) and "**Type** Progression" in card_text(with_picture)
    assert any(isinstance(i, discord.ui.Thumbnail) for i in with_picture.walk_children())
    assert card_images(report_card(5, _bug(), REF, expanded=False)) == []


def test_the_short_card_is_the_same_color_and_always_far_below_the_limit():
    view = report_card(5, _longest("*"), REF, "x.png", expanded=False)
    assert next(iter(view.children)).accent_color == discord.Color.red()
    assert view.content_length() < 1000


def test_the_facts_are_two_a_line_and_stay_on_their_line_even_with_long_names():
    long_names = repo.ReferenceData(
        bug_types=[repo.Option(1, "performance")],
        systems=[repo.Option(2, "inventory & containers")],
        platforms=[repo.Option(4, "steamdeck")],
        versions=[repo.Option(5, "0.8.0b")],
    )
    lines = card_text(report_card(5, _bug(), long_names, expanded=False)).splitlines()
    rows = lines[2:4]
    assert all(GAP in row for row in rows)
    assert rows[0].endswith("**System** Inventory & Con…")  # cut to FACT_CLIP characters
    assert rows[1].startswith("**Platform** Steam Deck")  # short enough to stay whole
    assert all(len(part.split("** ", 1)[1]) <= FACT_CLIP for row in rows for part in row.split(GAP))


def test_the_full_report_keeps_the_whole_name_of_a_long_option():
    long_names = repo.ReferenceData(systems=[repo.Option(2, "inventory & containers")])
    assert "**System** · Inventory & Containers" in card_text(report_card(5, _bug(), long_names))


def test_a_value_exactly_at_the_limit_is_not_cut_and_a_cut_never_leaves_a_space_before_the_dots():
    names = repo.ReferenceData(
        systems=[repo.Option(2, "abcdefghijklmnop"), repo.Option(3, "inventory abcd ef")],
    )
    assert len("Abcdefghijklmnop") == FACT_CLIP
    whole = card_text(report_card(5, _bug(system_id=2), names, expanded=False))
    assert "**System** Abcdefghijklmnop\n" in whole
    cut = card_text(report_card(5, _bug(system_id=3), names, expanded=False))
    assert "**System** Inventory Abcd…\n" in cut
