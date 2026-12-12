"""Input checks that don't need Discord or the database. Mirrors the limits in the schema."""

from __future__ import annotations

MAX_IMAGE_BYTES = 8 * 1024 * 1024  # matches attachments.size_bytes CHECK
_EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg"}
_NOT_AN_IMAGE = "Screenshots must be an image, such as PNG, JPEG, WebP, AVIF, HEIC or GIF."


def check_image(content_type: str | None, size_bytes: int) -> str | None:
    """A quick check before the form opens, so obvious mistakes are caught early.
    The content type only reflects the file's extension and may be missing; the
    real check is images.convert_image(), which decodes the file."""
    base_type = (content_type or "").split(";")[0].strip().lower()
    known_other = base_type and base_type != "application/octet-stream" and not base_type.startswith("image/")
    if known_other or base_type == "image/svg+xml":
        return _NOT_AN_IMAGE
    if size_bytes > MAX_IMAGE_BYTES:
        return "Screenshots must be 8 MB or smaller."
    if size_bytes <= 0:
        return "That file looks empty."
    return None


def safe_image_filename(report_id: int, image_type: str) -> str:
    """Our own filename for the staff post. Never reuse the uploader's filename:
    it can contain personal info (names, usernames) and odd characters."""
    return f"bug-{report_id}.{_EXTENSIONS[image_type]}"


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
