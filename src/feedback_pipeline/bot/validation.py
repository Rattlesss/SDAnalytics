"""Input checks that don't need Discord or the database. Mirrors the limits in the schema."""

from __future__ import annotations

ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp"}
MAX_IMAGE_BYTES = 8 * 1024 * 1024  # matches attachments.size_bytes CHECK


def check_image(content_type: str | None, size_bytes: int) -> str | None:
    """Return an error message for the user, or None if the image is acceptable."""
    base_type = (content_type or "").split(";")[0].strip().lower()
    if base_type not in ALLOWED_IMAGE_TYPES:
        return "Screenshots must be PNG, JPEG or WebP."
    if size_bytes > MAX_IMAGE_BYTES:
        return "Screenshots must be 8 MB or smaller."
    if size_bytes <= 0:
        return "That file looks empty."
    return None


def normalise_image_type(content_type: str) -> str:
    return content_type.split(";")[0].strip().lower()


def blank_to_none(text: str | None) -> str | None:
    """Discord sends '' for optional fields left empty; the schema wants NULL."""
    if text is None:
        return None
    text = text.strip()
    return text or None


def parse_option_id(value: str | None) -> int | None:
    """Autocomplete sends back the option id as a string. Anything else (a user typing
    free text and pressing enter) is treated as 'not chosen'."""
    if value is None or not value.strip().isdigit():
        return None
    return int(value)
