"""What the bot offers on the form: only active choices, A to Z, "Other" last, versions newest first."""

from __future__ import annotations

import pytest

from feedback_pipeline.bot import repository as repo


@pytest.fixture
async def ref(aconn):
    return await repo.load_reference_data(aconn)


def _names(options):
    return [o.name for o in options]


def test_other_always_goes_last_and_the_rest_is_a_to_z_ignoring_case():
    options = [
        repo.Option(1, "Other"),
        repo.Option(2, "zebra"),
        repo.Option(3, "Apple"),
        repo.Option(4, "mango"),
    ]
    assert _names(repo.sorted_options(options)) == ["Apple", "mango", "zebra", "Other"]
    assert _names(repo.sorted_options([])) == []


async def test_dropdowns_are_alphabetical_with_other_last(ref):
    assert _names(ref.bug_types) == [
        "Audio problem",
        "Crash or freeze",
        "Doesn't work as intended",
        "Exploit or cheat",
        "Lag or low FPS",
        "Progress or save lost",
        "Visual glitch",
        "Other",
    ]
    assert _names(ref.platforms) == ["Windows", "Steam Deck", "Linux", "macOS", "Other"]
    assert _names(ref.systems)[0] == "Base Building" and _names(ref.systems)[-1] == "Other"
    assert _names(ref.systems) == [*sorted(_names(ref.systems)[:-1], key=str.lower), "Other"]


async def test_versions_are_newest_first(ref):
    assert _names(ref.versions) == ["0.8.0c", "0.8.0b", "0.8.0"]


async def test_retired_choices_are_not_offered(ref):
    offered = _names(ref.bug_types) + _names(ref.systems) + _names(ref.versions) + _names(ref.locations)
    for retired in ("UI", "UI & Menus", "Saving & Loading", "Clothing & Equipment", "0.8"):
        assert retired not in offered


async def test_places_come_with_their_group_and_are_alphabetical_inside_it(ref):
    assert len(ref.locations) == 43
    by_group: dict[str, list[str]] = {}
    for place in ref.locations:
        by_group.setdefault(place.group, []).append(place.name)
    assert {g: len(n) for g, n in by_group.items()} == {"civilian": 18, "military": 16, "survivor": 9}
    for names in by_group.values():
        assert names == sorted(names, key=str.lower)


async def test_old_reports_can_still_be_labelled_with_retired_choices(aconn):
    names = await repo.load_all_names(aconn)
    assert "UI" in _names(names.bug_types) and "0.8" in _names(names.versions)
    assert "Saving & Loading" in _names(names.systems)
