"""Show text a player typed exactly as typed, on staff-facing cards and lists.

Display only: what is saved in the database is never changed. Embeds never ping, but they do render
markdown, so `[https://good.site](https://evil.site)` would show staff a link that looks like one thing
and opens another. Everything is escaped except plain URLs, which stay clickable on purpose: staff may
need to open a link a player posted, and a plain URL shows where it goes.
"""

from __future__ import annotations

import re

from discord.utils import escape_markdown, escape_mentions

# Characters that reorder or hide text on screen, so a link could look like something else.
_BIDI = dict.fromkeys(map(ord, "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"))
# An escape pair that escape_markdown already made, or one bracket or angle bracket still bare.
_BARE = re.compile(r"(\\.)|([\[\]<])", re.DOTALL)
_TRAILING_BACKSLASHES = re.compile(r"\\+$")


def literal(text: str) -> str:
    """Markdown, masked links, mentions and `<...>` syntax made inert; plain URLs untouched."""
    text = text.translate(_BIDI)
    # discord.py only escapes the first `[` of a line's link, so brackets are handled here.
    text = _BARE.sub(lambda m: m.group(1) or "\\" + m.group(2), escape_markdown(text))
    return escape_mentions(text)


def literal_clip(text: str, limit: int) -> str:
    """`literal(text)` cut to `limit` characters with a trailing "…", never in the middle of an escape."""
    shown = literal(text)
    if len(shown) <= limit:
        return shown
    shown = shown[: limit - 1]
    run = _TRAILING_BACKSLASHES.search(shown)
    if run and len(run.group()) % 2:  # an odd run of backslashes ends in a half escape
        shown = shown[:-1]
    return shown + "…"
