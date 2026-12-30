"""The quick checks on an uploaded screenshot, before the form opens."""

from __future__ import annotations

import pytest

from feedback_pipeline.bot.validation import MAX_IMAGE_BYTES, check_image

NOT_AN_IMAGE = "Screenshots must be an image, such as PNG, JPEG, WebP, AVIF, HEIC, or GIF."
TOO_BIG = "Screenshots must be 8 MB or smaller."
EMPTY = "That file looks empty."


@pytest.mark.parametrize("content_type", ["image/png", "image/jpeg", "IMAGE/PNG", "image/heic", "image/avif"])
def test_pictures_pass(content_type):
    assert check_image(content_type, 1000) is None


@pytest.mark.parametrize("content_type", [None, "", "application/octet-stream"])
def test_a_missing_or_generic_type_is_left_to_the_real_check(content_type):
    assert check_image(content_type, 1000) is None


@pytest.mark.parametrize(
    "content_type", ["application/pdf", "text/plain", "video/mp4", "image/svg+xml", "IMAGE/SVG+XML"]
)
def test_other_kinds_of_file_and_svg_are_refused(content_type):
    assert check_image(content_type, 1000) == NOT_AN_IMAGE


@pytest.mark.parametrize(
    "content_type, expected",
    [
        (
            "image/svg+xml; charset=utf-8",
            NOT_AN_IMAGE,
        ),  # parameters after ';' are ignored, not part of the type
        ("text/plain; charset=utf-8", NOT_AN_IMAGE),
        ("image/png; charset=binary", None),
        (" image/png ;x=y", None),
    ],
)
def test_parameters_after_the_type_are_ignored(content_type, expected):
    assert check_image(content_type, 1000) == expected


def test_the_size_limits_are_exact():
    assert MAX_IMAGE_BYTES == 8 * 1024 * 1024
    assert check_image("image/png", MAX_IMAGE_BYTES) is None
    assert check_image("image/png", MAX_IMAGE_BYTES + 1) == TOO_BIG
    assert check_image("image/png", 1) is None  # one byte is tiny but not empty
    assert check_image("image/png", 0) == EMPTY
    assert check_image("image/png", -1) == EMPTY
