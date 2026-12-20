"""Turning an uploaded picture into a clean PNG or JPEG."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from feedback_pipeline.bot import images
from feedback_pipeline.bot.images import BadImage, convert_image


def _picture(image_format, size=(32, 16), mode="RGB", **options) -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, size, "red").save(buffer, image_format, **options)
    return buffer.getvalue()


PNG_BYTES = _picture("PNG")


# --- image conversion -------------------------------------------------------------------


@pytest.mark.parametrize(
    "image_format, expected",
    [
        ("PNG", "image/png"),
        ("GIF", "image/png"),
        ("BMP", "image/png"),
        ("WEBP", "image/png"),
        ("JPEG", "image/jpeg"),
        ("AVIF", "image/jpeg"),
        ("HEIF", "image/jpeg"),
    ],
)
def test_common_formats_become_png_or_jpeg(image_format, expected):
    data, content_type = convert_image(_picture(image_format))
    assert content_type == expected
    with Image.open(io.BytesIO(data)) as result:
        assert result.get_format_mimetype() == expected and result.size == (32, 16)


def test_metadata_is_stripped_and_rotation_applied():
    exif = Image.Exif()
    exif[0x0110] = "SecretPhone"  # camera model
    exif[0x0112] = 6  # orientation: rotate 90 degrees
    data, _ = convert_image(_picture("JPEG", exif=exif))
    assert b"SecretPhone" not in data
    with Image.open(io.BytesIO(data)) as result:
        assert result.size == (16, 32) and not result.getexif()


def test_oversized_png_falls_back_to_smaller_jpeg(monkeypatch):
    monkeypatch.setattr(images, "MAX_IMAGE_BYTES", 20_000)
    buffer = io.BytesIO()
    Image.effect_noise((600, 600), 80).convert("RGBA").save(buffer, "PNG")
    data, content_type = convert_image(buffer.getvalue())
    assert content_type == "image/jpeg" and len(data) <= 20_000


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"# markdown file",
        b"MZ\x90\x00",
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 50,
        b'<svg xmlns="http://www.w3.org/2000/svg"/>',
        _picture("TIFF"),
    ],
)
def test_non_images_and_refused_formats(data):
    with pytest.raises(BadImage):
        convert_image(data)


def test_huge_dimensions_are_refused(monkeypatch):
    monkeypatch.setattr(images, "MAX_PIXELS", 100)
    with pytest.raises(BadImage, match="too large"):
        convert_image(PNG_BYTES)


def test_multi_picture_jpeg_from_phones_is_accepted():
    buffer = io.BytesIO()
    second = Image.new("RGB", (32, 16), "blue")
    Image.new("RGB", (32, 16), "red").save(buffer, "MPO", save_all=True, append_images=[second])
    assert convert_image(buffer.getvalue())[1] == "image/jpeg"
