"""Turn an uploaded picture into a clean PNG or JPEG.

Every screenshot is decoded and saved again, so that:
  - only real pictures get through, whatever the file is called;
  - formats Discord can't preview (HEIC, BMP...) become ones it can;
  - hidden metadata (GPS position, camera, device names) is dropped.
"""

from __future__ import annotations

import contextlib
import io

from PIL import Image, ImageCms, ImageOps
from pillow_heif import register_heif_opener

from .validation import MAX_IMAGE_BYTES

register_heif_opener()

# Only these decoders are ever run. SVG, PDF, PSD, TIFF etc. are refused.
INPUT_FORMATS = ("PNG", "JPEG", "WEBP", "AVIF", "HEIF", "GIF", "BMP")  # JPEG also covers MPO
# Already lossy, so saving them as PNG would only make them much bigger.
_LOSSY_FORMATS = {"JPEG", "MPO", "AVIF", "HEIF"}
# A small file can decode to a huge picture, and the server has 1 GB of RAM.
# 25 million covers a 6K screenshot.
MAX_PIXELS = 25_000_000


class BadImage(Exception):
    """The message is shown to the user."""


def convert_image(data: bytes) -> tuple[bytes, str]:
    """Return (clean image bytes, content type). Raises BadImage."""
    try:
        with Image.open(io.BytesIO(data), formats=INPUT_FORMATS) as source:
            if source.width * source.height > MAX_PIXELS:
                raise BadImage("The image's dimensions are too large.")
            lossy = source.format in _LOSSY_FORMATS
            picture = _upright_srgb(source)  # animations: first frame only
    except BadImage:
        raise
    except Exception as error:  # decoders raise many types on bad input
        raise BadImage("The attachment isn't an image the bot can read.") from error

    if not lossy:
        encoded = _encode(picture, "PNG")
        if len(encoded) <= MAX_IMAGE_BYTES:
            return encoded, "image/png"

    picture = _flatten(picture)
    while True:
        encoded = _encode(picture, "JPEG", quality=90)
        if len(encoded) <= MAX_IMAGE_BYTES:
            return encoded, "image/jpeg"
        picture = picture.resize((picture.width * 3 // 4, picture.height * 3 // 4))


def _upright_srgb(source: Image.Image) -> Image.Image:
    """A copy of the pixels only, rotated the way the camera meant, in sRGB."""
    picture = ImageOps.exif_transpose(source)  # before the EXIF data is thrown away
    transparent = picture.mode in ("RGBA", "LA", "PA") or "transparency" in picture.info
    profile = picture.info.get("icc_profile")
    picture = picture.convert("RGBA" if transparent else "RGB")
    if profile:  # e.g. Mac and iPhone wide-colour screenshots
        with contextlib.suppress(ImageCms.PyCMSError):  # unusable profile: keep the colours as they are
            converted = ImageCms.profileToProfile(
                picture, io.BytesIO(profile), ImageCms.createProfile("sRGB"), outputMode=picture.mode
            )
            if converted is not None:
                picture = converted
    picture.info = {}
    return picture


def _flatten(picture: Image.Image) -> Image.Image:
    """JPEG has no transparency, so put transparent pictures on white."""
    if picture.mode != "RGBA":
        return picture
    background = Image.new("RGB", picture.size, "white")
    background.paste(picture, mask=picture.getchannel("A"))
    return background


def _encode(picture: Image.Image, image_format: str, **options) -> bytes:
    buffer = io.BytesIO()
    picture.save(buffer, image_format, **options)
    return buffer.getvalue()
