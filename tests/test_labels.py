"""Display-only dropdown labels: nicer capitals, same names in the database."""

from __future__ import annotations

import pytest

from feedback_pipeline.bot.labels import display_label


@pytest.mark.parametrize(
    ("stored", "shown"),
    [
        ("crash", "Crash"),
        ("exploit", "Exploit"),
        ("ui", "UI"),
        ("performance", "Performance"),
        ("other", "Other"),
        ("windows", "Windows"),
        ("linux [unspported]", "Linux [Unsupported]"),
        ("MacOS [unspported]", "macOS [Unsupported]"),
        ("macos", "macOS"),
        ("MacOS", "macOS"),
        ("Steamdeck", "Steam Deck"),
        ("Other", "Other"),
        ("weapons & combat", "Weapons & Combat"),
        ("enemies & ai", "Enemies & AI"),
        ("inventory & containers", "Inventory & Containers"),
        ("ui & menus", "UI & Menus"),
        ("saving & loading", "Saving & Loading"),
        ("world & exploration", "World & Exploration"),
    ],
)
def test_reference_names_get_nice_labels(stored, shown):
    assert display_label(stored) == shown


@pytest.mark.parametrize(
    "name",
    [
        "Oil Rig",
        "FOB Bravo",
        "Laboratory 1",
        "The Aurora Astrophysical Observatory",
        "Crashed Ship Safe Zone",
        "0.8.0b",
        "0.8",
        "",
    ],
)
def test_names_that_are_already_fine_stay_as_they_are(name):
    assert display_label(name) == name


def test_small_words_stay_lowercase_except_at_the_start():
    assert display_label("the end of days") == "The End of Days"
    assert display_label("and so on") == "And So On"


def test_a_typo_is_fixed_even_in_a_name_with_capitals():
    assert display_label("Linux [Unspported]") == "Linux [Unsupported]"


def test_formatting_twice_changes_nothing():
    for name in ("ui & menus", "linux [unspported]", "Steamdeck", "crash"):
        once = display_label(name)
        assert display_label(once) == once
