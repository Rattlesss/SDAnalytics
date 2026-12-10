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


# File signatures ("magic bytes"). The content type Discord reports comes from the
# file's extension, so a renamed file (virus.exe -> virus.png) passes check_image().
# This looks at the actual bytes instead.
_EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


def sniff_image_type(data: bytes) -> str | None:
    """Return the real image type from the file's first bytes, or None if it isn't
    a PNG, JPEG or WebP."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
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
