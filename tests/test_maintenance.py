"""The hand-off between the running bot and the updater (deploy/update.sh).

The bot keeps two tiny files in /tmp so the updater can swap it in without cutting anyone off:
  - a count of open /report drafts (a number, never who), which the updater waits to reach zero;
  - a "draining" flag the updater sets right before the swap, so people who start /report get a
    polite "try again shortly" instead of a draft that is about to be lost.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import pytest

from fakes import FakeBot
from feedback_pipeline.bot import maintenance as mt
from feedback_pipeline.bot import report_panel as rp
from feedback_pipeline.bot.__main__ import FeedbackBot

ROOT = Path(__file__).resolve().parent.parent
BIG_ID = 123456789012345678  # a Discord-sized user ID


def count(tmp_path) -> str:
    return (tmp_path / mt.OPEN_DRAFTS).read_text().strip()


# --- the draft counter ------------------------------------------------------------------------


def test_a_new_registry_says_zero_right_away(tmp_path):
    mt.PanelRegistry()
    assert count(tmp_path) == "0"  # the file existing at all tells the updater this bot can be waited on


def test_the_count_follows_the_open_drafts(tmp_path):
    panels = mt.PanelRegistry()
    panels[1], panels[2] = object(), object()
    assert count(tmp_path) == "2"
    panels[1] = object()  # the same person starting over is still one draft
    assert count(tmp_path) == "2"
    del panels[1]
    assert count(tmp_path) == "1"


@pytest.mark.parametrize(
    "change",
    [
        lambda p: p.pop(1),
        lambda p: p.pop(99, None),
        lambda p: p.popitem(),
        lambda p: p.clear(),
        lambda p: p.update({7: object()}),
        lambda p: p.setdefault(8, object()),
        lambda p: p.__delitem__(1),
    ],
    ids=["pop", "pop-missing", "popitem", "clear", "update", "setdefault", "del"],
)
def test_every_way_of_changing_the_registry_updates_the_count(tmp_path, change):
    panels = mt.PanelRegistry()
    panels[1] = object()
    change(panels)
    assert count(tmp_path) == str(len(panels))


def test_the_file_holds_only_a_number_never_a_person(tmp_path):
    panels = mt.PanelRegistry()
    panels[BIG_ID] = object()
    text = (tmp_path / mt.OPEN_DRAFTS).read_text()
    assert re.fullmatch(r"\d+\n?", text) and str(BIG_ID) not in text


def test_writing_leaves_no_temporary_files_behind(tmp_path):
    panels = mt.PanelRegistry()
    for user in range(5):
        panels[user] = object()
    assert sorted(p.name for p in tmp_path.iterdir()) == [mt.OPEN_DRAFTS]


def test_an_unwritable_folder_never_breaks_a_command(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(mt, "STATE_DIR", tmp_path / "does-not-exist")
    with caplog.at_level(logging.WARNING):
        panels = mt.PanelRegistry()
        panels[BIG_ID] = object()
    assert len(panels) == 1  # the bot carried on
    assert str(BIG_ID) not in caplog.text


def test_the_real_bot_uses_the_registry():
    bot = FeedbackBot(database_url="postgresql://unused", guild_id=1)
    assert isinstance(bot.report_panels, mt.PanelRegistry)


async def test_finishing_a_panel_lowers_the_count(tmp_path):
    bot = FakeBot()
    bot.report_panels = mt.PanelRegistry()
    panel = rp.ReportPanel(bot, BIG_ID)
    bot.report_panels[BIG_ID] = panel
    assert count(tmp_path) == "1"
    await panel.expire()
    assert count(tmp_path) == "0"


# --- draining ---------------------------------------------------------------------------------


def test_draining_follows_the_flag_file(tmp_path):
    assert mt.is_draining() is False
    (tmp_path / mt.DRAINING).touch()
    assert mt.is_draining() is True
    (tmp_path / mt.DRAINING).unlink()
    assert mt.is_draining() is False


def test_the_updating_message_is_plain_and_kind():
    assert "press the button again" in mt.UPDATING and "minute" in mt.UPDATING
    assert not re.search(r"\b(error|fail|broke)", mt.UPDATING, re.IGNORECASE)


# --- the contract with deploy/update.sh ------------------------------------------------------


def test_the_updater_reads_the_same_file_names_the_bot_writes():
    script = (ROOT / "deploy" / "drain.sh").read_text()
    assert f"{mt.DEFAULT_STATE_DIR}/{mt.OPEN_DRAFTS}" in script
    assert f"{mt.DEFAULT_STATE_DIR}/{mt.DRAINING}" in script


def test_the_files_live_in_a_private_in_memory_folder_of_the_bot_container():
    # Not the shared /tmp: a folder only the bot's own user can use, which vanishes with the container.
    compose = (ROOT / "docker-compose.prod.yml").read_text()
    assert Path("/run/sdbot") == mt.DEFAULT_STATE_DIR
    assert "- /run/sdbot:size=1m,mode=0700,uid=10001,gid=10001" in compose
    assert "--uid 10001" in (ROOT / "Dockerfile").read_text()  # the owner the folder is handed to


async def test_a_failing_disk_is_reported_once_not_on_every_change(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(mt, "STATE_DIR", tmp_path / "does-not-exist")
    monkeypatch.setattr(mt, "_warned", False)
    with caplog.at_level(logging.WARNING):
        panels = mt.PanelRegistry()
        for user in range(5):
            panels[user] = object()
    assert caplog.text.count("couldn't record") == 1
    assert [r.getMessage() for r in caplog.records] == [
        "couldn't record the open draft count; an update can't wait for open drafts"
    ]


def test_nothing_in_the_status_files_could_hold_a_name():
    source = (ROOT / "src" / "feedback_pipeline" / "bot" / "maintenance.py").read_text()
    assert "user" not in re.sub(r"#.*|\"\"\".*?\"\"\"", "", source, flags=re.DOTALL).lower()
