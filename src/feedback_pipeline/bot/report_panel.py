"""The /report panel: one private (ephemeral) message the reporter clicks around in.

Flow: choose Bug or Suggestion -> a checklist card (describe it, pick details,
optional screenshot) -> Submit. Nothing is written to the database until Submit,
so an abandoned draft leaves no trace. The draft rules are in report_draft.py and
the pop-up forms in report_forms.py.

Only the reporter ever sees this panel. The finished report card is posted to the
private staff channel chosen with /set-report-channel, never where /report was run.
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import time
from datetime import datetime

import discord

from . import repository as repo
from .cards import post_report_card
from .report_draft import (
    BUG,
    CANCELLED,
    DAILY_LIMIT,
    DAILY_WINDOW_HOURS,
    EXPIRED,
    FORM_TIMEOUT,
    IDLE_TIMEOUT,
    REPLACED,
    SCREENSHOT_NAME,
    STALE_GRACE,
    SUBMIT_COOLDOWN,
    SUGGESTION,
    UNLISTED,
    DetailField,
    IdleTimer,
    ReportDraft,
    clip,
    draft_note,
    option_pages,
    page_range,
    start_subtext,
)
from .report_forms import BugDescriptionModal, ScreenshotModal, SuggestionDescriptionModal
from .staff import report_label

log = logging.getLogger("feedback_bot")


# ---------------------------------------------------------------------------
# Simple one-off messages (expired, cancelled, thank you)
# ---------------------------------------------------------------------------
def notice_view(text: str) -> discord.ui.LayoutView:
    view = discord.ui.LayoutView(timeout=None)
    view.add_item(discord.ui.Container(discord.ui.TextDisplay(text)))
    view.stop()  # nothing to click
    return view


# ---------------------------------------------------------------------------
# The panel
# ---------------------------------------------------------------------------
class ReportPanel(discord.ui.LayoutView):
    def __init__(self, bot, user_id: int, draft: ReportDraft | None = None):
        super().__init__(timeout=None)  # lifetime is managed by IdleTimer instead
        self.bot = bot
        self.user_id = user_id
        self.draft = draft or ReportDraft()
        self.state = "active"  # active | expired | replaced | cancelled | submitted
        self.is_staff = False  # set by whoever opens the panel; staff are not held to the daily limit
        self.notice: str | None = None  # one-off message shown in the panel (e.g. bad image)
        self.last_interaction: discord.Interaction | None = None
        self.timer = IdleTimer(self.expire)
        self.render()

    # --- lifecycle --------------------------------------------------------------
    def start(self, interaction: discord.Interaction) -> None:
        self.last_interaction = interaction
        self.timer.reset(IDLE_TIMEOUT)

    def touch(self, interaction: discord.Interaction, seconds: float = IDLE_TIMEOUT) -> None:
        self.last_interaction = interaction
        self.timer.reset(seconds)

    def _finish(self, state: str) -> None:
        self.state = state
        self.timer.cancel()
        if self.bot.report_panels.get(self.user_id) is self:
            del self.bot.report_panels[self.user_id]
        if state != "replaced":  # a replacement panel takes over the draft
            self.draft.forget()
        # Keep answering clicks on this old message for a while, then stop listening.
        asyncio.get_running_loop().call_later(STALE_GRACE, self.stop)

    async def expire(self) -> None:
        if self.state != "active":
            return
        self._finish("expired")
        log.info("report draft expired")
        if self.last_interaction is not None:
            with contextlib.suppress(discord.HTTPException):  # the interaction token may be too old by now
                await self.last_interaction.edit_original_response(view=notice_view(EXPIRED), attachments=[])

    def discard(self) -> None:
        """The person asked to be forgotten: drop the draft and close the panel."""
        self._finish("cancelled")

    def replace(self) -> ReportDraft:
        """A new /report took over: hand the draft on."""
        draft = self.draft
        self._finish("replaced")
        return draft

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if self.state == "active":
            return True
        text = REPLACED if self.state == "replaced" else EXPIRED
        await interaction.response.edit_message(view=notice_view(text), attachments=[])
        return False

    # --- rendering --------------------------------------------------------------
    def render(self) -> None:
        self.clear_items()
        if self.draft.kind is None:
            self._render_choose()
        else:
            self._render_checklist()

    def _button(
        self, label: str, callback, style=discord.ButtonStyle.secondary, **kwargs
    ) -> discord.ui.Button:
        button: discord.ui.Button[ReportPanel] = discord.ui.Button(label=label, style=style, **kwargs)
        button.callback = callback  # type: ignore[method-assign]  # discord.py's documented way
        return button

    def _render_choose(self) -> None:
        self.add_item(
            discord.ui.Container(
                discord.ui.TextDisplay(
                    "## What would you like to send?\n"
                    "Report something that's broken, or share an idea to make the game better."
                ),
                discord.ui.ActionRow(
                    self._button("Report a bug", self._choose_bug, discord.ButtonStyle.primary, emoji="🐞"),
                    self._button(
                        "Suggest something", self._choose_suggestion, discord.ButtonStyle.primary, emoji="💡"
                    ),
                ),
                discord.ui.Separator(),
                discord.ui.TextDisplay(start_subtext()),
            )
        )
        self.add_item(discord.ui.ActionRow(self._button("Cancel", self._cancel, discord.ButtonStyle.danger)))

    def _render_checklist(self) -> None:
        d = self.draft
        is_bug = d.kind == BUG
        done, todo = "✅", "⚪"
        container: discord.ui.Container[ReportPanel] = discord.ui.Container()

        heading = "## 🐞 Report a bug" if is_bug else "## 💡 Suggest something"
        container.add_item(
            discord.ui.TextDisplay(f"{heading}\nFill in each part, in any order, then press **Submit**.")
        )
        container.add_item(discord.ui.Separator())

        # 1. Description
        if d.described:
            summary = f"{done} **{clip(d.title or "", 80)}**\n{clip(d.description or "", 180)}"
        else:
            what = (
                "what went wrong and how to make it happen" if is_bug else "your idea and why it would help"
            )
            summary = f"{todo} **Describe it**\nA title, and {what}."
        container.add_item(
            discord.ui.Section(
                discord.ui.TextDisplay(summary),
                accessory=self._button(
                    "Edit" if d.described else "Write it up",
                    self._open_describe,
                    discord.ButtonStyle.secondary if d.described else discord.ButtonStyle.primary,
                    emoji="✏️",
                ),
            )
        )
        container.add_item(discord.ui.Separator())

        # 2. Details (dropdowns)
        mark = done if d.details_done() else todo
        container.add_item(discord.ui.TextDisplay(f"{mark} **Details**"))
        for detail in d.details():
            options = getattr(self.bot.ref, detail.ref_kind)
            pages = option_pages(options, detail.hidden)
            current = d.answers.get(detail.column, ...)  # ... = not answered
            current_value = UNLISTED if current is None else (str(current) if current is not ... else None)
            for page in pages:
                placeholder = detail.label if len(pages) == 1 else f"{detail.label} · {page_range(page)}"
                select: discord.ui.Select[ReportPanel] = discord.ui.Select(
                    placeholder=placeholder[:150],
                    min_values=0 if d.kind not in detail.required_for else 1,
                    max_values=1,
                    options=[
                        discord.SelectOption(label=label[:100], value=value, default=value == current_value)
                        for label, value in page
                    ],
                )
                select.callback = self._make_select_callback(detail, select)  # type: ignore[method-assign]  # discord.py's documented way
                container.add_item(discord.ui.ActionRow(select))

        # 3. Screenshot (bugs only)
        if is_bug:
            container.add_item(discord.ui.Separator())
            if d.screenshot:
                container.add_item(
                    discord.ui.Section(
                        discord.ui.TextDisplay(
                            f"{done} **Screenshot**\nAttached. Hidden data has been removed."
                        ),
                        accessory=discord.ui.Thumbnail(f"attachment://{self.screenshot_filename()}"),
                    )
                )
                container.add_item(
                    discord.ui.ActionRow(
                        self._button("Replace", self._open_screenshot, emoji="🖼️"),
                        self._button("Remove", self._remove_screenshot),
                    )
                )
            else:
                container.add_item(
                    discord.ui.Section(
                        discord.ui.TextDisplay(f"{todo} **Screenshot** (optional)\nOne image, up to 8 MB."),
                        accessory=self._button("Add", self._open_screenshot, emoji="🖼️"),
                    )
                )

        if self.notice:
            container.add_item(discord.ui.TextDisplay(f"⚠️ {self.notice}"))
        container.add_item(discord.ui.Separator())
        if not d.ready:
            container.add_item(discord.ui.TextDisplay(f"-# Still needed: {', '.join(d.missing())}."))
        container.add_item(discord.ui.TextDisplay(draft_note()))
        self.add_item(container)

        self.add_item(
            discord.ui.ActionRow(
                self._button(
                    f"Submit {report_label(BUG if is_bug else SUGGESTION).lower()}",
                    self._submit,
                    discord.ButtonStyle.success,
                    disabled=not d.ready,
                ),
                self._button("Back", self._back),
                self._button("Cancel", self._cancel, discord.ButtonStyle.danger),
            )
        )

    def screenshot_filename(self) -> str:
        image_type = self.draft.screenshot[1] if self.draft.screenshot else "image/png"
        return f"{SCREENSHOT_NAME}.{'jpg' if image_type == 'image/jpeg' else 'png'}"

    def screenshot_file(self) -> discord.File | None:
        if not self.draft.screenshot:
            return None
        return discord.File(io.BytesIO(self.draft.screenshot[0]), filename=self.screenshot_filename())

    async def refresh(self, interaction: discord.Interaction, **kwargs) -> None:
        """Re-render and update the panel message in reply to this interaction."""
        self.render()
        self.notice = None  # shown once
        await interaction.response.edit_message(view=self, **kwargs)

    # --- callbacks ----------------------------------------------------------------
    async def _choose_bug(self, interaction: discord.Interaction) -> None:
        self.touch(interaction)
        self.draft.kind = BUG
        await self.refresh(interaction)

    async def _choose_suggestion(self, interaction: discord.Interaction) -> None:
        self.touch(interaction)
        self.draft.kind = SUGGESTION
        await self.refresh(interaction)

    async def _back(self, interaction: discord.Interaction) -> None:
        self.touch(interaction)
        self.draft.kind = None  # what was typed is kept, in case they come back
        await self.refresh(interaction)

    async def _cancel(self, interaction: discord.Interaction) -> None:
        self._finish("cancelled")
        await interaction.response.edit_message(view=notice_view(CANCELLED), attachments=[])

    def _make_select_callback(self, detail: DetailField, select: discord.ui.Select):
        async def _picked(interaction: discord.Interaction) -> None:
            self.touch(interaction)
            if not select.values:
                self.draft.answers.pop(detail.column, None)
            elif select.values[0] == UNLISTED:
                self.draft.answers[detail.column] = None
            else:
                self.draft.answers[detail.column] = int(select.values[0])
            await self.refresh(interaction)

        return _picked

    async def _open_describe(self, interaction: discord.Interaction) -> None:
        self.touch(interaction, FORM_TIMEOUT)  # typing sends no events: don't expire meanwhile
        modal = BugDescriptionModal(self) if self.draft.kind == BUG else SuggestionDescriptionModal(self)
        await interaction.response.send_modal(modal)

    async def _open_screenshot(self, interaction: discord.Interaction) -> None:
        self.touch(interaction, FORM_TIMEOUT)
        await interaction.response.send_modal(ScreenshotModal(self))

    async def _remove_screenshot(self, interaction: discord.Interaction) -> None:
        self.touch(interaction)
        self.draft.screenshot = None
        await self.refresh(interaction, attachments=[])

    async def _daily_limit_reached(self) -> datetime | None:
        """When they may send again if they are over the daily limit. A broken check never blocks a report."""
        if self.is_staff:
            return None
        try:
            async with self.bot.pool.connection() as conn:
                return await repo.daily_limit_until(conn, self.user_id, DAILY_LIMIT, DAILY_WINDOW_HOURS)
        except Exception:
            log.exception("checking the daily report limit failed")
            return None

    async def _submit(self, interaction: discord.Interaction) -> None:
        self.touch(interaction)
        if not self.draft.ready:
            await self.refresh(interaction)
            return
        last = self.bot.last_submit.get(self.user_id)
        if last is not None and (wait := SUBMIT_COOLDOWN - (time.monotonic() - last)) > 0:
            self.notice = f"You can send another report in {wait:.0f} seconds. Your draft is kept."
            await self.refresh(interaction)
            return

        if reopens_at := await self._daily_limit_reached():
            self.notice = (
                f"You've reached the limit of {DAILY_LIMIT} reports in {DAILY_WINDOW_HOURS} hours. "
                f"You can send another <t:{int(reopens_at.timestamp())}:R>. Your draft is kept."
            )
            await self.refresh(interaction)
            return

        await interaction.response.defer()
        report = self.draft.to_report()
        screenshot = self.draft.screenshot
        try:
            async with self.bot.pool.connection() as conn, conn.transaction():
                report_id = await repo.create_report(conn, self.user_id, report)
        except Exception:
            log.exception("saving report failed")
            self.notice = "Something went wrong saving your report. Please try again in a moment."
            self.render()
            self.notice = None
            await interaction.edit_original_response(view=self)
            return
        self.bot.last_submit[self.user_id] = time.monotonic()
        log.info("%s #%s saved", report.kind, report_id)
        self._finish("submitted")

        note = await post_report_card(self.bot, report_id, report, screenshot)
        label = report_label(report.kind)
        text = f"### ✅ Thanks! Your {label.lower()} was saved as **{label} #{report_id}**."
        if note:
            text += f"\n{note}"
        text += "\nStaff will take a look. You can close this message."
        await interaction.edit_original_response(view=notice_view(text), attachments=[])
