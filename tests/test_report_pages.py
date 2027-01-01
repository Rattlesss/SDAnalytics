"""The report panel's pages: a compact checklist, then Details and Location one level down."""

from __future__ import annotations

import discord
import pytest

from fakes import FakeBot, FakeInteraction, buttons, card_text, make_ref, selects
from feedback_pipeline.bot import report_draft as rd
from feedback_pipeline.bot import report_panel as rp


def _panel(kind="bug", **answers):
    panel = rp.ReportPanel(
        FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind=kind, answers=answers)
    )
    return panel


def _text(panel):
    return card_text(panel)


async def _press(panel, label):
    click = FakeInteraction()
    await buttons(panel)[label].callback(click)
    return click


async def _pick(panel, index, value):
    select = selects(panel)[index]
    select._values = [value]
    click = FakeInteraction()
    await select.callback(click)
    return click


def _defaults(select):
    return [o.label for o in select.options if o.default]


# --- the checklist ----------------------------------------------------------------------------


def test_the_checklist_has_no_dropdowns_on_it():
    panel = _panel()
    assert selects(panel) == []
    assert {"Choose details", "Pick a place", "Write it up", "Add"} <= set(buttons(panel))
    panel.timer.cancel()


def test_the_checklist_summarizes_what_was_picked_in_plain_words():
    panel = _panel(bug_type_id=1, system_id=2, platform_id=1, version_id=1, used_mods=0, location_id=4)
    text = _text(panel)
    assert "✅ **Details**\nCrash or freeze · System 1 · Windows · 0.8.0c · Mods: No" in text
    place = make_ref().get("locations", 4).name
    assert f"✅ **Location**\n{place}" in text
    assert {"Edit details", "Change place"} <= set(buttons(panel))
    panel.timer.cancel()


def test_an_unpicked_checklist_says_what_each_part_is_for():
    text = _text(_panel())
    assert "⚪ **Details**" in text and "what went wrong" in text.lower()
    assert "⚪ **Location**" in text


def test_the_other_choice_reads_other_not_blank():
    panel = _panel(bug_type_id=None, system_id=1)
    assert "Other / not listed · System 0" in _text(panel)


# --- the Details page -------------------------------------------------------------------------


async def test_choose_details_opens_the_details_page_and_back_returns():
    panel = _panel()
    click = await _press(panel, "Choose details")
    assert panel.page == "details" and click.edits
    assert [s.placeholder for s in selects(panel)] == [
        "What went wrong?",
        "Where in the game?",
        "What are you playing on?",
        "Which game version?",
        "Have you ever used mods?",
    ]
    await _press(panel, "Back to report")
    assert panel.page == "report" and selects(panel) == []
    panel.timer.cancel()


async def test_picking_on_the_details_page_stays_on_it_and_keeps_the_pick_selected():
    panel = _panel()
    await _press(panel, "Choose details")
    await _pick(panel, 0, "2")
    assert panel.page == "details" and panel.draft.answers == {"bug_type_id": 2}
    assert _defaults(selects(panel)[0]) == ["Visual glitch"]
    panel.timer.cancel()


async def test_the_details_lists_come_in_the_order_they_are_given():
    panel = _panel()
    await _press(panel, "Choose details")
    assert [o.label for o in selects(panel)[0].options] == ["Crash or freeze", "Visual glitch", "Other"]
    assert [o.label for o in selects(panel)[3].options][:2] == ["0.8.0c", "0.8.0b"]
    panel.timer.cancel()


async def test_a_suggestion_only_asks_where_in_the_game():
    panel = _panel("suggestion")
    await _press(panel, "Choose details")
    assert [s.placeholder for s in selects(panel)] == ["Where in the game?"]
    panel.timer.cancel()


async def test_the_back_button_is_the_main_one_once_the_required_parts_are_done():
    panel = _panel(bug_type_id=1, system_id=1, platform_id=1, version_id=1, used_mods=1)
    await _press(panel, "Edit details")
    assert buttons(panel)["Back to report"].style == discord.ButtonStyle.success
    panel.timer.cancel()


async def test_an_unfinished_details_page_says_what_is_still_needed():
    panel = _panel(bug_type_id=1)
    await _press(panel, "Edit details")
    assert "Still needed: where in the game, platform, game version, mods." in _text(panel)
    panel.timer.cancel()


def test_the_location_hint_asks_where_it_happened_for_a_bug_and_where_it_would_go_for_a_suggestion():
    bug, suggestion = _panel("bug"), _panel("suggestion")
    assert "Where it happened, if it matters." in _text(bug)
    assert "Where it would go, if it matters." in _text(suggestion)
    assert "happened" not in _text(suggestion)
    bug.timer.cancel()
    suggestion.timer.cancel()


# --- the Location page ------------------------------------------------------------------------


async def test_the_location_page_says_loudly_to_pick_only_one():
    panel = _panel()
    await _press(panel, "Pick a place")
    text = _text(panel)
    assert panel.page == "location"
    assert "**Pick ONE place.**" in text and "only one of the three lists" in text
    assert "replaces" in text and "Nothing picked yet" in text
    panel.timer.cancel()


async def test_there_is_one_dropdown_per_group_holding_only_that_groups_places():
    panel = _panel()
    await _press(panel, "Pick a place")
    assert [s.placeholder for s in selects(panel)] == [
        "Cities & Civilian Locations",
        "Military & Government",
        "Survivor Areas & Safe Zones",
    ]
    ref = make_ref()
    for select, group in zip(selects(panel), ("civilian", "military", "survivor"), strict=True):
        assert {o.label for o in select.options} == {p.name for p in ref.locations if p.group == group}
    panel.timer.cancel()


async def test_picking_a_place_records_it_and_names_it():
    panel = _panel()
    await _press(panel, "Pick a place")
    ref = make_ref()
    civilian = next(p for p in ref.locations if p.group == "civilian")
    await _pick(panel, 0, str(civilian.id))
    assert panel.draft.answers == {"location_id": civilian.id}
    assert f"You picked: **{civilian.name}**" in _text(panel)
    assert _defaults(selects(panel)[0]) == [civilian.name]
    panel.timer.cancel()


async def test_picking_from_a_second_list_replaces_the_first_and_clears_the_others():
    panel = _panel()
    await _press(panel, "Pick a place")
    ref = make_ref()
    civilian = next(p for p in ref.locations if p.group == "civilian")
    military = next(p for p in ref.locations if p.group == "military")
    await _pick(panel, 0, str(civilian.id))
    await _pick(panel, 1, str(military.id))
    assert panel.draft.answers == {"location_id": military.id}
    assert _defaults(selects(panel)[0]) == [] and _defaults(selects(panel)[1]) == [military.name]
    assert civilian.name not in _text(panel).split("You picked:")[1]
    panel.timer.cancel()


async def test_clearing_a_list_removes_only_its_own_pick():
    panel = _panel()
    await _press(panel, "Pick a place")
    ref = make_ref()
    civilian = next(p for p in ref.locations if p.group == "civilian")
    await _pick(panel, 0, str(civilian.id))
    select = selects(panel)[1]  # a different list: clearing it must not clear the pick
    select._values = []
    await select.callback(FakeInteraction())
    assert panel.draft.answers == {"location_id": civilian.id}
    select = selects(panel)[0]
    select._values = []
    await select.callback(FakeInteraction())
    assert panel.draft.answers == {}
    panel.timer.cancel()


async def test_the_clear_button_removes_the_pick_and_is_off_when_there_is_none():
    panel = _panel()
    await _press(panel, "Pick a place")
    assert buttons(panel)["Clear"].disabled
    await _pick(panel, 0, str(make_ref().locations[0].id))
    assert not buttons(panel)["Clear"].disabled
    await _press(panel, "Clear")
    assert panel.draft.answers == {} and "Nothing picked yet" in _text(panel)
    panel.timer.cancel()


async def test_done_goes_back_to_the_checklist_showing_the_place():
    panel = _panel()
    await _press(panel, "Pick a place")
    place = make_ref().locations[0]
    await _pick(
        panel, 0 if place.group == "civilian" else 1 if place.group == "military" else 2, str(place.id)
    )
    await _press(panel, "Done")
    assert panel.page == "report" and place.name in _text(panel)
    panel.timer.cancel()


async def test_a_place_works_for_suggestions_too():
    panel = _panel("suggestion")
    assert "Pick a place" in buttons(panel)
    panel.timer.cancel()


# --- limits and housekeeping ------------------------------------------------------------------


@pytest.mark.parametrize("page", ["report", "details", "location"])
@pytest.mark.parametrize("kind", ["bug", "suggestion"])
def test_every_page_fits_discords_limits_even_with_long_text(page, kind):
    panel = _panel(kind)
    panel.draft.title, panel.draft.description = "t" * 200, "d" * 4000
    panel.draft.screenshot = (b"png", "image/png")
    panel.notice = "n" * 200
    panel.page = page
    panel.render()
    assert panel.total_children_count <= 40 and panel.content_length() <= 4000
    panel.timer.cancel()


async def test_cancel_works_from_a_page_below_the_checklist():
    panel = _panel()
    await _press(panel, "Choose details")
    await buttons(panel)["Cancel"].callback(FakeInteraction())
    assert panel.state == "cancelled"


async def test_the_mods_question_is_a_plain_yes_or_no_with_no_other_choice_and_no_support_callout():
    panel = _panel()
    await _press(panel, "Choose details")
    mods = selects(panel)[4]
    assert [o.label for o in mods.options] == ["Yes", "No"]
    await _pick(panel, 4, "0")  # "No" is a real answer, not "nothing picked"
    assert panel.draft.answers == {"used_mods": 0}
    assert _defaults(selects(panel)[4]) == ["No"]
    assert "mod" not in _text(panel).lower().replace("mods: no", "").replace("still needed", "")
    panel.timer.cancel()


async def test_unsupported_platforms_are_marked_in_the_dropdown_only():
    panel = _panel()
    await _press(panel, "Choose details")
    labels = [o.label for o in selects(panel)[2].options]
    assert labels == ["Windows", "Linux [Unsupported]", "Other"]
    panel.timer.cancel()


async def test_a_bug_has_an_optional_extra_detail_row_that_opens_its_own_form():
    panel = _panel()
    assert "⚪ **Extra detail**" in _text(panel) and "Add" in buttons(panel)
    click = await _press(panel, "Add detail")
    assert click.modals and type(click.modals[0]).__name__ == "BugExtraModal"
    panel.timer.cancel()


def test_the_extra_detail_row_lists_what_was_written_and_a_suggestion_has_no_such_row():
    panel = _panel()
    panel.draft.steps, panel.draft.actual = "1. go", "it broke"
    panel.render()
    assert "✅ **Extra detail**\nSteps to reproduce · What happened instead" in _text(panel)
    assert "Edit detail" in buttons(panel)
    suggestion = _panel("suggestion")
    assert "Extra detail" not in _text(suggestion)
    panel.timer.cancel(), suggestion.timer.cancel()


def test_required_parts_wear_a_tag_until_they_are_done_and_the_still_needed_line_is_gone():
    panel = _panel()
    text = _text(panel)
    assert "**Describe it** (required)" in text and "**Details** (required)" in text
    assert "Still needed" not in text and "Required before" not in text
    assert "(optional)" not in text  # only the required parts are labeled
    assert "(required)" not in text.split("Extra detail")[1].split("**Details**")[0]
    assert text.count("(required)") == 2
    assert "The grey optional sections aren't required, but more detail is highly encouraged." in text
    assert "It helps us reproduce the bug!" in text
    suggestion = _text(_panel("suggestion"))
    assert suggestion.count("(required)") == 1 and "highly encouraged" not in suggestion
    done = _panel(bug_type_id=1, system_id=1, platform_id=1, version_id=1, used_mods=1)
    done.draft.title, done.draft.description = "t", "d"
    done.render()
    assert "(required)" not in _text(done) and "highly encouraged" in _text(done)
    for p in (panel, done):
        p.timer.cancel()


def test_describe_it_says_what_to_write_for_each_kind():
    assert "A title, what went wrong, and how to reproduce it." in _text(_panel())
    assert "A title, your idea, and why it would help." in _text(_panel("suggestion"))


async def test_the_location_page_asks_where_it_happened_for_a_bug_and_where_it_would_go_for_a_suggestion():
    bug, suggestion = _panel("bug"), _panel("suggestion")
    await _press(bug, "Pick a place")
    await _press(suggestion, "Pick a place")
    assert "## 📍 Where did it happen?" in _text(bug)
    assert "## 📍 Where would it go?" in _text(suggestion)
    assert "happen" not in _text(suggestion)
    bug.timer.cancel()
    suggestion.timer.cancel()
