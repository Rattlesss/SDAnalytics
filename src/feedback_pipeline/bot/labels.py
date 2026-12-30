"""How dropdown choices read on screen. Display only: the stored names and ids never change."""

from __future__ import annotations

import re

# Whole names that need more than capitals. Keys are lowercase.
_NAMES = {"steamdeck": "Steam Deck", "macos": "macOS", "macos [unspported]": "macOS [Unsupported]"}
# Single words: acronyms and typos in the seed data.
_WORDS = {"ui": "UI", "ai": "AI", "unspported": "Unsupported", "unsupported": "Unsupported"}
_SMALL = {"and", "of", "the", "or", "in", "to"}
_WORD = re.compile(r"[A-Za-z]+")


def display_label(name: str) -> str:
    """ "ui & menus" -> "UI & Menus". Names that are already formatted pass through."""
    if name.lower() in _NAMES:
        return _NAMES[name.lower()]
    if any(c.isdigit() for c in name):  # version labels like "0.8.0b", "Laboratory 1"
        return name
    return _WORD.sub(lambda m: _word(m.group(), m.start() == _first_letter(name)), name)


def _first_letter(name: str) -> int:
    match = _WORD.search(name)
    return match.start() if match else -1


def _word(word: str, first: bool) -> str:
    if word.lower() in _WORDS and (word.islower() or word.lower() == "unspported"):
        return _WORDS[word.lower()]
    if not word.islower():  # already has capitals: leave it
        return word
    if word in _SMALL and not first:
        return word
    return word.capitalize()
