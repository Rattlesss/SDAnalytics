"""The report panel's three pages: the checklist, Details (the dropdowns) and Location (pick one place).

They are drawn in the same private message as the checklist, one at a time, so the checklist itself
stays short. Everything here only changes the in-memory draft; nothing is saved before Submit.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord

from .report_draft import (
    BUG,
    LOCATION,
    LOCATION_GROUPS,
    SUGGESTION,
    UNLISTED,
    UNLISTED_LABEL,
    clip,
    draft_note,
    dropdown_choices,
)
from .staff import report_label

if TYPE_CHECKING:
    from .report_panel import ReportPanel

PAGE_REPORT, PAGE_DETAILS, PAGE_LOCATION = "report", "details", "location"
# Discord text can't be colored, so only the required parts are labeled; it goes away once the part is done.
REQUIRED_TAG = "(required)"
OPTIONAL_HINT = (
    "-# The grey optional sections aren't required, but more detail is highly encouraged. "
    "It helps us reproduce the bug!"
)
EXTRA_HINT = "Steps to reproduce, what you expected, and what happened instead."


def _answer_name(panel: ReportPanel, ref_kind: str, option_id: int | None) -> str:
    option = panel.bot.ref.get(ref_kind, option_id) if option_id is not None else None
    return option.name if option else UNLISTED_LABEL


def details_summary(panel: ReportPanel) -> str:
    """What has been picked so far, in the order it is asked ("" if nothing yet)."""
    answers = panel.draft.answers
    return " · ".join(
        f.prefix + _answer_name(panel, f.ref_kind, answers[f.column])
        for f in panel.draft.details()
        if f.column in answers
    )


def location_name(panel: ReportPanel) -> str | None:
    place_id = panel.draft.answers.get(LOCATION.column)
    place = panel.bot.ref.get("locations", place_id) if place_id is not None else None
    return place.name if place else None


def _go(panel: ReportPanel, page: str):
    async def go(interaction: discord.Interaction) -> None:
        panel.touch(interaction)
        panel.page = page
        await panel.refresh(interaction)

    return go


def _bottom_row(panel: ReportPanel, *items: discord.ui.Button) -> None:
    panel.add_item(
        discord.ui.ActionRow(*items, panel._button("Cancel", panel._cancel, discord.ButtonStyle.danger))
    )


# --- Details ----------------------------------------------------------------------------------


def render_details_page(panel: ReportPanel) -> None:
    d = panel.draft
    icon = "🐞" if d.kind == BUG else "💡"
    container: discord.ui.Container[ReportPanel] = discord.ui.Container(
        discord.ui.TextDisplay(f"## {icon} Details\nChoose one answer from each list."),
        discord.ui.Separator(),
    )
    for detail in d.details():
        current = d.answers.get(detail.column, ...)  # ... = not answered yet
        current_value = UNLISTED if current is None else (str(current) if current is not ... else None)
        choices = dropdown_choices(getattr(panel.bot.ref, detail.ref_kind), detail.unlisted)
        select: discord.ui.Select[ReportPanel] = discord.ui.Select(
            placeholder=detail.label,
            min_values=0 if d.kind not in detail.required_for else 1,
            max_values=1,
            options=[
                discord.SelectOption(label=label[:100], value=value, default=value == current_value)
                for label, value in choices
            ],
        )
        select.callback = _picked_detail(panel, detail, select)  # type: ignore[method-assign]
        container.add_item(discord.ui.ActionRow(select))
    missing = d.missing_details()
    if missing:
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(f"-# Still needed: {', '.join(missing)}."))
    panel.add_item(container)
    style = discord.ButtonStyle.success if d.details_done() else discord.ButtonStyle.secondary
    _bottom_row(panel, panel._button("Back to report", _go(panel, PAGE_REPORT), style, emoji="↩️"))


def _picked_detail(panel: ReportPanel, detail, select: discord.ui.Select):
    async def picked(interaction: discord.Interaction) -> None:
        panel.touch(interaction)
        if not select.values:
            panel.draft.answers.pop(detail.column, None)
        elif select.values[0] == UNLISTED:
            panel.draft.answers[detail.column] = None
        else:
            panel.draft.answers[detail.column] = int(select.values[0])
        await panel.refresh(interaction)

    return picked


# --- Location ---------------------------------------------------------------------------------


def render_location_page(panel: ReportPanel) -> None:
    ref, answers = panel.bot.ref, panel.draft.answers
    current = answers.get(LOCATION.column)
    picked = location_name(panel)
    status = f"📍 You picked: **{picked}**" if picked else "Nothing picked yet. This part is optional."
    container: discord.ui.Container[ReportPanel] = discord.ui.Container(
        discord.ui.TextDisplay(
            f"## 📍 {'Where did it happen?' if panel.draft.kind == BUG else 'Where would it go?'}\n"
            "**Pick ONE place.** Choose from only one of the three lists below. "
            "If you choose again, your new pick replaces the old one."
        ),
        discord.ui.Separator(),
        discord.ui.TextDisplay(status),
        discord.ui.Separator(),
    )
    for group, label in LOCATION_GROUPS:
        places = [p for p in ref.locations if p.group == group]
        select: discord.ui.Select[ReportPanel] = discord.ui.Select(
            placeholder=label,
            min_values=0,
            max_values=1,
            options=[
                discord.SelectOption(label=p.name[:100], value=str(p.id), default=p.id == current)
                for p in places
            ]
            or [discord.SelectOption(label="(none)", value="0")],
        )
        select.callback = _picked_place(panel, group, select)  # type: ignore[method-assign]
        container.add_item(discord.ui.ActionRow(select))
    panel.add_item(container)

    async def clear(interaction: discord.Interaction) -> None:
        panel.touch(interaction)
        answers.pop(LOCATION.column, None)
        await panel.refresh(interaction)

    _bottom_row(
        panel,
        panel._button("Done", _go(panel, PAGE_REPORT), discord.ButtonStyle.success, emoji="✅"),
        panel._button("Clear", clear, disabled=picked is None),
    )


def _picked_place(panel: ReportPanel, group: str, select: discord.ui.Select):
    async def picked(interaction: discord.Interaction) -> None:
        panel.touch(interaction)
        answers = panel.draft.answers
        if select.values:
            answers[LOCATION.column] = int(select.values[0])  # one place only: a new pick replaces the old
        else:
            current = answers.get(LOCATION.column)
            place = panel.bot.ref.get("locations", current) if current is not None else None
            if place is not None and place.group == group:  # clearing a list only clears its own pick
                del answers[LOCATION.column]
        await panel.refresh(interaction)

    return picked


# --- The checklist ----------------------------------------------------------------------------


def render_checklist_page(panel: ReportPanel) -> None:
    d = panel.draft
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
            "A title, what went wrong, and how to reproduce it."
            if is_bug
            else "A title, your idea, and why it would help."
        )
        summary = f"{todo} **Describe it** {REQUIRED_TAG}\n{what}"
    container.add_item(
        discord.ui.Section(
            discord.ui.TextDisplay(summary),
            accessory=panel._button(
                "Edit" if d.described else "Write it up",
                panel._open_describe,
                discord.ButtonStyle.secondary if d.described else discord.ButtonStyle.primary,
                emoji="✏️",
            ),
        )
    )
    container.add_item(discord.ui.Separator())

    # 1b. Steps and the rest: their own optional form (a bug only)
    if is_bug:
        written = [
            label
            for label, text in (
                ("Steps to reproduce", d.steps),
                ("What you expected", d.expected),
                ("What happened instead", d.actual),
            )
            if text
        ]
        container.add_item(
            discord.ui.Section(
                discord.ui.TextDisplay(
                    f"{done if written else todo} **Extra detail**\n" f"{' · '.join(written) or EXTRA_HINT}"
                ),
                accessory=panel._button(
                    "Edit detail" if written else "Add detail", panel._open_extra, emoji="🔎"
                ),
            )
        )
        container.add_item(discord.ui.Separator())

    # 2. Details, on their own page
    summary = details_summary(panel)
    mark = done if d.details_done() else todo
    what = (
        "What went wrong, where, platform, version, and mods."
        if is_bug
        else "Where in the game your idea fits (optional)."
    )
    container.add_item(
        discord.ui.Section(
            discord.ui.TextDisplay(
                f"{mark} **Details**{' ' + REQUIRED_TAG if is_bug and not d.details_done() else ''}\n"
                f"{clip(summary, 150) if summary else what}"
            ),
            accessory=panel._button(
                "Edit details" if summary else "Choose details",
                panel._open_page(PAGE_DETAILS),
                discord.ButtonStyle.secondary if d.details_done() else discord.ButtonStyle.primary,
                emoji="🧩",
            ),
        )
    )
    container.add_item(discord.ui.Separator())

    # 3. Location, also on its own page
    place = location_name(panel)
    container.add_item(
        discord.ui.Section(
            discord.ui.TextDisplay(
                f"{done if place else todo} **Location**\n"
                f"{place or ('Where it happened' if d.kind == BUG else 'Where it would go')}, if it matters."
            ),
            accessory=panel._button(
                "Change place" if place else "Pick a place", panel._open_page(PAGE_LOCATION), emoji="📍"
            ),
        )
    )

    # 4. Screenshot (bugs only)
    if is_bug:
        container.add_item(discord.ui.Separator())
        if d.screenshot:
            container.add_item(
                discord.ui.Section(
                    discord.ui.TextDisplay(f"{done} **Screenshot**\nAttached. Hidden data has been removed."),
                    accessory=discord.ui.Thumbnail(f"attachment://{panel.screenshot_filename()}"),
                )
            )
            container.add_item(
                discord.ui.ActionRow(
                    panel._button("Replace", panel._open_screenshot, emoji="🖼️"),
                    panel._button("Remove", panel._remove_screenshot),
                )
            )
        else:
            container.add_item(
                discord.ui.Section(
                    discord.ui.TextDisplay(f"{todo} **Screenshot**\nOne image, up to 8 MB."),
                    accessory=panel._button("Add", panel._open_screenshot, emoji="🖼️"),
                )
            )

    if panel.notice:
        container.add_item(discord.ui.TextDisplay(f"⚠️ {panel.notice}"))
    container.add_item(discord.ui.Separator())
    if is_bug:
        container.add_item(discord.ui.TextDisplay(OPTIONAL_HINT))
    container.add_item(discord.ui.TextDisplay(draft_note()))
    panel.add_item(container)

    panel.add_item(
        discord.ui.ActionRow(
            panel._button(
                f"Submit {report_label(BUG if is_bug else SUGGESTION).lower()}",
                panel._submit,
                discord.ButtonStyle.success,
                disabled=not d.ready,
            ),
            panel._button("Back", panel._back),
            panel._button("Cancel", panel._cancel, discord.ButtonStyle.danger),
        )
    )
