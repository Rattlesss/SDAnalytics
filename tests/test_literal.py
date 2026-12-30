"""User text shows literally on staff cards: no disguised links, formatting, mentions or headings."""

import pytest

from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.literal import literal, literal_clip
from feedback_pipeline.bot.privacy_commands import my_data_message
from feedback_pipeline.bot.staff import report_embed


def test_a_masked_link_is_shown_as_text():
    assert literal("[https://good.site](https://evil.site)") == "\\[https://good.site\\](https://evil.site)"


def test_every_bracket_is_escaped_not_just_the_first():
    out = literal("see [a] and [b](https://evil.site)")
    assert out == "see \\[a\\] and \\[b\\](https://evil.site)"
    assert "[" not in out.replace("\\[", "")


def test_image_syntax_and_angle_bracket_links_are_inert():
    assert literal("![i](https://e.co/p.png)") == "!\\[i\\](https://e.co/p.png)"
    assert literal("<https://e.co>") == "\\<https://e.co>"


def test_a_plain_url_stays_clickable():
    assert literal("go to https://example.com/a_b_c?x=*1*") == "go to https://example.com/a_b_c?x=*1*"


def test_a_backslash_before_a_bracket_cannot_cancel_the_escape():
    out = literal("\\[x](https://evil.site)")
    assert out == "\\\\\\[x\\](https://evil.site)"


@pytest.mark.parametrize("text", ["<@123>", "<@!123>", "<@&5>", "<#9>", "<:smile:1>", "</cmd:1>"])
def test_mention_like_syntax_is_inert(text):
    assert literal(text).startswith("\\<")


def test_everyone_and_here_are_broken_up():
    assert literal("@everyone @here") == "@\u200beveryone @\u200bhere"


def test_formatting_headings_and_quotes_are_escaped():
    out = literal("**b** _i_ ~~s~~ ||spoiler|| `c`\n# head\n- item\n> quote\n-# small")
    for raw in ("**b**", "||spoiler||", "~~s~~", "\n# ", "\n- ", "\n> ", "\n-# "):
        assert raw not in out
    assert "\\`c\\`" in out


def test_text_direction_tricks_are_removed():
    assert literal("a\u202eb\u2066c") == "abc"


def test_unicode_and_emoji_are_kept_and_text_is_not_shortened():
    text = "Ünïcödé 日本語 🧟 " + "x" * 5000
    assert literal(text) == text


def test_an_empty_string_stays_empty():
    assert literal("") == ""


# --- cutting to length ------------------------------------------------------------------------


def test_clipping_never_leaves_half_an_escape():
    assert literal_clip("a*b", 3) == "a…"  # "a\*b" cut after "a\" would escape the dots
    assert literal_clip("a*b", 4) == "a\\*b"  # fits exactly: untouched


def test_clipping_drops_only_the_half_escape():
    assert literal_clip("ab*c", 4) == "ab…"


def test_clipping_keeps_complete_pairs_of_backslashes():
    assert literal_clip("\\\\\\", 5) == "\\\\\\\\…"  # three typed backslashes show as six; cut to two pairs


def test_clipped_text_is_never_longer_than_the_limit():
    for limit in range(2, 12):
        assert len(literal_clip("*_[<" * 5, limit)) <= limit


# --- on the card ------------------------------------------------------------------------------

HOSTILE = "[trusted](https://evil.site) <@1> @everyone **x**"
SAFE = "\\[trusted\\](https://evil.site) \\<@1> @\u200beveryone \\*\\*x\\*\\*"


def _report(**fields):
    base = {"title": "t", "description": "d", "bug_type_id": 1}
    return repo.NewReport(**{**base, **fields})


def test_the_card_shows_every_player_written_part_literally():
    report = _report(
        title=HOSTILE,
        description=HOSTILE,
        steps_to_reproduce=HOSTILE,
        expected_behavior=HOSTILE,
        actual_behavior=HOSTILE,
    )
    embed = report_embed(7, report, repo.ReferenceData())
    assert embed.title == f"Bug #7: {SAFE}"
    assert embed.description == SAFE
    assert [f.value for f in embed.fields if f.name in ("Steps to reproduce", "Expected", "Actual")] == [
        SAFE
    ] * 3


def test_the_card_still_fits_discords_limits_after_escaping():
    nasty = "*" * 5000
    embed = report_embed(
        1, _report(title=nasty, description=nasty, steps_to_reproduce=nasty), repo.ReferenceData()
    )
    assert len(embed.title) <= 256 and len(embed.description) <= 4096
    assert all(len(f.value) <= 1024 for f in embed.fields)
    assert not embed.title.endswith("\\") and not embed.description.endswith("\\")


def test_a_suggestion_card_is_escaped_too():
    embed = report_embed(2, _report(kind="suggestion", title=HOSTILE), repo.ReferenceData())
    assert embed.title == f"Suggestion #2: {SAFE}"


def test_my_data_shows_titles_literally():
    from datetime import datetime

    reports = [repo.MyReport(1, "bug", HOSTILE, "new", datetime(2026, 12, 29))]
    assert SAFE in my_data_message(reports)
