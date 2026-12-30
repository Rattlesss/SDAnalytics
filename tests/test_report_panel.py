"""The /report panel: layout limits, clicking through, submitting, expiring."""

from __future__ import annotations

import io

from PIL import Image

from fakes import (
    FakeBot,
    FakeInteraction,
    as_admin,
    buttons,
    card_text,
    full_bug,
    make_ref,
    png_bytes,
)
from feedback_pipeline.bot import report_draft as rd
from feedback_pipeline.bot import report_forms as rf
from feedback_pipeline.bot import report_panel as rp
from feedback_pipeline.bot import repository as repo
from feedback_pipeline.bot.staff import report_card


async def test_worst_case_panel_fits_discord_limits():
    panel = rp.ReportPanel(FakeBot(ref=make_ref(locations=60)), user_id=1)
    assert panel.total_children_count <= 40
    panel.draft = full_bug()
    panel.draft.title, panel.draft.description = "t" * 200, "d" * 4000
    panel.draft.screenshot = (b"png", "image/png")
    panel.notice = "n" * 200
    panel.render()
    assert panel.total_children_count <= 40  # Discord: at most 40 components
    assert panel.content_length() <= 4000  # Discord: at most 4000 characters of text


async def test_the_first_screen_links_the_policy_and_the_checklist_states_the_timeout():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1)
    text = str(panel.to_components())
    assert rd.PRIVACY_URL in text and "agree to the terms" in text
    assert "Nothing is saved" not in text and "/forget-me" not in text
    panel.draft = rd.ReportDraft(kind="bug")
    panel.render()
    text = str(panel.to_components())
    assert "15 minutes of inactivity" in text and "until you press Submit" in text
    assert "stores your Discord user ID with the report" in text and rd.PRIVACY_URL in text


async def test_submit_is_disabled_until_ready():
    def submit_button(panel):
        return next(
            i
            for i in panel.walk_children()
            if isinstance(i, rp.discord.ui.Button) and i.label.startswith("Submit")
        )

    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    assert submit_button(panel).disabled
    panel.draft = full_bug()
    panel.render()
    assert not submit_button(panel).disabled


async def test_picking_a_dropdown_value_updates_the_draft():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    select = next(i for i in panel.walk_children() if isinstance(i, rp.discord.ui.Select))
    select._values = ["2"]  # what Discord would send
    interaction = FakeInteraction()
    await select.callback(interaction)
    assert panel.draft.answers == {"bug_type_id": 2}
    assert interaction.edits  # the panel was redrawn
    panel.timer.cancel()


async def test_submit_saves_report_and_posts_card_to_staff_channel(aconn):
    bot = FakeBot(aconn, make_ref())
    ref = await repo.load_reference_data(aconn)
    draft = rd.ReportDraft(
        kind="bug",
        title="Car explodes",
        description="It explodes",
        answers={
            "bug_type_id": ref.bug_types[0].id,
            "system_id": ref.systems[0].id,
            "platform_id": None,
            "version_id": ref.versions[0].id,
        },
    )
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(buffer, "PNG")
    draft.screenshot = (buffer.getvalue(), "image/png")
    panel = rp.ReportPanel(bot, user_id=4242, draft=draft)
    bot.report_panels[4242] = panel

    interaction = FakeInteraction()
    await panel._submit(interaction)

    row = await (
        await aconn.execute(
            "SELECT r.id, r.kind, rp.discord_uid FROM reports r JOIN reporters rp ON rp.id = r.reporter_id "
            "WHERE r.title = 'Car explodes'"
        )
    ).fetchone()
    assert row[1:] == ("bug", 4242)
    card = bot.channel.sent[0]
    assert f"-# 🐞 Bug #{row[0]}\n## Car explodes" in card_text(card["view"])
    assert card["file"].filename == f"bug-{row[0]}.png"
    assert "4242" not in str(card["view"].to_components())  # no identity in the staff channel
    thanks = str(interaction.edits[-1]["view"].to_components())
    assert f"Bug #{row[0]}" in thanks
    assert panel.state == "submitted" and 4242 not in bot.report_panels
    assert panel.draft == rd.ReportDraft()  # draft wiped from memory


async def test_second_submit_within_a_minute_is_held_back(aconn):
    bot = FakeBot(aconn, make_ref())
    bot.last_submit[1] = rp.time.monotonic()
    draft = rd.ReportDraft(kind="suggestion", title="t", description="d")
    panel = rp.ReportPanel(bot, user_id=1, draft=draft)
    interaction = FakeInteraction()
    await panel._submit(interaction)
    assert bot.channel.sent == [] and panel.state == "active" and panel.draft.title == "t"
    assert "seconds" in str(interaction.edits[-1]["view"].to_components())
    panel.timer.cancel()


async def test_expired_draft_is_wiped_and_old_panel_says_so():
    bot = FakeBot(ref=make_ref())
    panel = rp.ReportPanel(bot, user_id=1, draft=full_bug())
    bot.report_panels[1] = panel
    await panel.expire()
    assert panel.state == "expired" and 1 not in bot.report_panels
    assert panel.draft == rd.ReportDraft()

    late_click = FakeInteraction()
    assert await panel.interaction_check(late_click) is False
    assert "expired" in str(late_click.edits[-1]["view"].to_components())


async def test_new_report_command_takes_over_the_draft():
    bot = FakeBot(ref=make_ref())
    old = rp.ReportPanel(bot, user_id=1, draft=full_bug())
    bot.report_panels[1] = old
    draft = old.replace()
    assert draft.title == "Car explodes" and old.state == "replaced"
    assert 1 not in bot.report_panels


async def test_suggestion_is_saved_and_gets_its_own_card(aconn):
    report_id = await repo.create_report(
        aconn, 9, repo.NewReport(title="More cars", description="Please", kind="suggestion", system_id=1)
    )
    async with as_admin(aconn):
        row = await (
            await aconn.execute("SELECT kind FROM suggestions WHERE id = %s", (report_id,))
        ).fetchone()
    assert row == ("suggestion",)

    missing = await repo.reports_missing_card(aconn, 10)
    card = next(m for m in missing if m.report_id == report_id)
    text = card_text(report_card(report_id, card.report, await repo.load_all_names(aconn)))
    assert f"-# 💡 Suggestion #{report_id}\n## More cars" in text
    assert "**Type**" not in text and "**Platform**" not in text and "**System**" in text


async def test_choose_then_back_keeps_what_was_typed():
    bot = FakeBot(ref=make_ref())
    panel = rp.ReportPanel(bot, user_id=1)
    interaction = FakeInteraction()

    await buttons(panel)["Report a bug"].callback(interaction)
    assert panel.draft.kind == "bug" and "Submit bug" in buttons(panel)
    panel.draft.title = "kept"
    await buttons(panel)["Back"].callback(interaction)
    assert panel.draft.kind is None and panel.draft.title == "kept"
    await buttons(panel)["Suggest something"].callback(interaction)
    assert panel.draft.kind == "suggestion" and "Submit suggestion" in buttons(panel)
    panel.timer.cancel()


async def test_cancel_wipes_the_draft_and_says_nothing_was_saved():
    bot = FakeBot(ref=make_ref())
    panel = rp.ReportPanel(bot, user_id=1, draft=full_bug())
    bot.report_panels[1] = panel
    interaction = FakeInteraction()
    await buttons(panel)["Cancel"].callback(interaction)
    assert panel.state == "cancelled" and panel.draft == rd.ReportDraft() and 1 not in bot.report_panels
    assert "Nothing was saved" in str(interaction.edits[-1]["view"].to_components())


async def test_describe_buttons_open_the_right_form_and_pause_the_idle_clock():
    bot = FakeBot(ref=make_ref())
    panel = rp.ReportPanel(bot, user_id=1, draft=rd.ReportDraft(kind="bug"))
    interaction = FakeInteraction()
    await buttons(panel)["Write it up"].callback(interaction)
    assert isinstance(interaction.modals[-1], rf.BugDescriptionModal)

    panel.draft.kind = "suggestion"
    panel.render()
    await buttons(panel)["Write it up"].callback(interaction)
    assert isinstance(interaction.modals[-1], rf.SuggestionDescriptionModal)
    assert interaction.modals[-1].timeout == rd.FORM_TIMEOUT  # long enough to write in
    panel.timer.cancel()


async def test_screenshot_can_be_replaced_and_removed():
    bot = FakeBot(ref=make_ref())
    draft = full_bug()
    draft.screenshot = (png_bytes(), "image/png")
    panel = rp.ReportPanel(bot, user_id=1, draft=draft)
    interaction = FakeInteraction()
    await buttons(panel)["Replace"].callback(interaction)
    assert isinstance(interaction.modals[-1], rf.ScreenshotModal)
    await buttons(panel)["Remove"].callback(interaction)
    assert panel.draft.screenshot is None and interaction.edits[-1]["attachments"] == []
    assert "Add" in buttons(panel)
    panel.timer.cancel()


async def test_failed_save_keeps_the_draft_and_posts_nothing(aconn, monkeypatch):
    async def broken(conn, uid, report):
        raise RuntimeError("database is down")

    monkeypatch.setattr(rp.repo, "create_report", broken)
    bot = FakeBot(aconn, make_ref())
    panel = rp.ReportPanel(bot, user_id=1, draft=full_bug())
    interaction = FakeInteraction()
    await panel._submit(interaction)
    assert panel.state == "active" and panel.draft.title == "Car explodes"
    assert bot.channel.sent == [] and 1 not in bot.last_submit
    assert "Something went wrong" in str(interaction.edits[-1]["view"].to_components())
    panel.timer.cancel()


async def test_submit_without_a_report_channel_still_saves(aconn):
    bot = FakeBot(aconn, make_ref())
    bot.channel = None
    panel = rp.ReportPanel(
        bot, user_id=2, draft=rd.ReportDraft(kind="suggestion", title="t", description="d")
    )
    interaction = FakeInteraction()
    await panel._submit(interaction)
    assert panel.state == "submitted"
    assert "was saved as" in str(interaction.edits[-1]["view"].to_components())
    assert len(await repo.reports_missing_card(aconn, 10)) >= 1  # recoverable with /backfill


async def test_submit_pressed_too_early_just_redraws():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    interaction = FakeInteraction()
    await panel._submit(interaction)
    assert interaction.edits and panel.state == "active"
    panel.timer.cancel()


async def test_other_peoples_clicks_are_not_possible_by_design():
    """Panels are ephemeral (only the reporter receives them) and kept per user ID."""
    bot = FakeBot(ref=make_ref())
    a, b = rp.ReportPanel(bot, user_id=1), rp.ReportPanel(bot, user_id=2)
    bot.report_panels.update({1: a, 2: b})
    a.draft.kind = "bug"
    assert b.draft.kind is None
    a.timer.cancel()
    b.timer.cancel()


async def test_expire_survives_a_dead_interaction_token():
    class Dead(FakeInteraction):
        async def edit_original_response(self, **kwargs):
            raise rp.discord.HTTPException(
                type("R", (), {"status": 404, "reason": "gone"})(), "token expired"
            )

    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=full_bug())
    panel.last_interaction = Dead()
    await panel.expire()
    assert panel.state == "expired" and panel.draft == rd.ReportDraft()
    await panel.expire()  # a second call changes nothing


async def test_with_two_location_pages_only_the_last_pick_is_selected():
    panel = rp.ReportPanel(
        FakeBot(ref=make_ref(locations=40)), user_id=1, draft=rd.ReportDraft(kind="suggestion")
    )

    def location_selects():
        return [
            i
            for i in panel.walk_children()
            if isinstance(i, rp.discord.ui.Select) and i.placeholder.startswith("Where in the world")
        ]

    assert len(location_selects()) == 2
    for index in (0, 1, 0):
        select = location_selects()[index]
        select._values = [select.options[0].value]
        await select.callback(FakeInteraction())
        chosen = [o.value for s in location_selects() for o in s.options if o.default]
        assert chosen == [select.options[0].value]  # exactly one, on the page just used
        assert list(panel.draft.answers) == ["location_id"]
    panel.timer.cancel()


async def test_dropdown_labels_are_tidied_on_the_panel():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    select = next(i for i in panel.walk_children() if isinstance(i, rp.discord.ui.Select))
    assert [o.label for o in select.options] == ["Crash", "UI", "Other"]
    assert [o.value for o in select.options] == ["1", "2", "3"]
    panel.timer.cancel()


def test_the_describe_button_says_what_it_does_and_the_to_do_marker_is_not_a_blank_square():
    panel = rp.ReportPanel(FakeBot(ref=make_ref()), user_id=1, draft=rd.ReportDraft(kind="bug"))
    assert "Write it up" in buttons(panel)
    assert "Write" not in buttons(panel)
    text = " ".join(getattr(c, "content", "") for c in panel.walk_children())
    assert "⬜" not in text and "⚪" in text
    panel.timer.cancel()
