"""What conversion does to the pixels: transparency, color profiles, the JPEG fallback and its limits."""

from __future__ import annotations

import io

import pytest
from PIL import Image, ImageCms

from feedback_pipeline.bot import images
from feedback_pipeline.bot.images import BadImage, convert_image


def png(image: Image.Image, **options) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "PNG", **options)
    return buffer.getvalue()


def open_result(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


# --- transparency ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["RGBA", "LA", "PA"])
def test_pictures_with_an_alpha_channel_keep_it(mode):
    assert images._upright_srgb(Image.new(mode, (2, 2))).mode == "RGBA"


def test_a_palette_picture_with_a_transparent_color_keeps_its_transparency():
    palette = Image.new("P", (2, 2), 0)
    palette.info["transparency"] = 0
    assert images._upright_srgb(palette).mode == "RGBA"


@pytest.mark.parametrize("mode", ["RGB", "L", "P"])
def test_pictures_without_transparency_stay_opaque(mode):
    assert images._upright_srgb(Image.new(mode, (2, 2))).mode == "RGB"


def test_a_transparent_png_stays_transparent_through_the_whole_conversion():
    source = Image.new("RGBA", (4, 4), (255, 0, 0, 0))
    data, content_type = convert_image(png(source))
    with open_result(data) as result:
        assert content_type == "image/png" and result.mode == "RGBA" and result.getpixel((0, 0))[3] == 0


def test_flattening_puts_transparent_areas_on_white_and_keeps_opaque_ones():
    picture = Image.new("RGBA", (2, 1))
    picture.putpixel((0, 0), (255, 0, 0, 0))  # transparent red
    picture.putpixel((1, 0), (0, 0, 255, 255))  # opaque blue
    flat = images._flatten(picture)
    assert (
        flat.mode == "RGB"
        and flat.getpixel((0, 0)) == (255, 255, 255)
        and flat.getpixel((1, 0)) == (0, 0, 255)
    )


def test_flattening_leaves_pictures_without_alpha_alone():
    picture = Image.new("RGB", (2, 2), "red")
    assert images._flatten(picture) is picture


# --- color profiles --------------------------------------------------------------------------------------


SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


class Spy:
    """Stands in for the two color-management calls, recording how they were used."""

    def __init__(self, monkeypatch, result):
        self.conversions, self.profiles = [], []
        self._result = result

        def convert(picture, source, target, **options):
            self.conversions.append((picture, source.read(), target, options))
            return self._result

        def create(name, *args):
            self.profiles.append(name)
            return "target-profile"

        monkeypatch.setattr(images.ImageCms, "profileToProfile", convert)
        monkeypatch.setattr(images.ImageCms, "createProfile", create)


def tagged(mode="RGB", color="red"):
    picture = Image.new(mode, (4, 4), color)
    picture.info["icc_profile"] = SRGB
    return picture


@pytest.mark.parametrize("mode, output", [("RGB", "RGB"), ("RGBA", "RGBA")])
def test_a_color_profile_is_converted_to_srgb_with_the_right_arguments(monkeypatch, mode, output):
    marker = Image.new(output, (4, 4), "blue")
    spy = Spy(monkeypatch, marker)
    result = images._upright_srgb(tagged(mode))
    ((picture, profile_bytes, target, options),) = spy.conversions
    assert result is marker  # the converted picture is the one that is kept
    assert picture.mode == output and profile_bytes == SRGB
    assert target == "target-profile" and spy.profiles == ["sRGB"] and options == {"outputMode": output}


def test_if_conversion_gives_nothing_the_original_pixels_are_kept(monkeypatch):
    Spy(monkeypatch, None)
    assert images._upright_srgb(tagged(color="red")).getpixel((0, 0)) == (255, 0, 0)


def test_a_real_srgb_profile_converts_without_changing_the_colors():
    result = images._upright_srgb(tagged(color=(10, 120, 240)))
    assert result.mode == "RGB" and result.getpixel((0, 0)) == pytest.approx((10, 120, 240), abs=2)


def test_an_unusable_profile_is_ignored_and_the_colors_are_kept():
    picture = Image.new("RGB", (4, 4), "red")
    picture.info["icc_profile"] = b"this is not a color profile"
    assert images._upright_srgb(picture).getpixel((0, 0)) == (255, 0, 0)


def test_no_profile_means_no_conversion(monkeypatch):
    spy = Spy(monkeypatch, None)
    images._upright_srgb(Image.new("RGB", (2, 2)))
    assert spy.conversions == []


def test_the_pictures_info_is_emptied_so_nothing_hidden_is_saved():
    assert images._upright_srgb(tagged()).info == {}


# --- limits and the JPEG fallback ---------------------------------------------------------------------------


def test_the_pixel_limit_is_exact(monkeypatch):
    source = png(Image.new("RGB", (32, 16), "red"))
    monkeypatch.setattr(images, "MAX_PIXELS", 32 * 16)
    assert convert_image(source)[1] == "image/png"  # exactly at the limit is fine
    monkeypatch.setattr(images, "MAX_PIXELS", 32 * 16 - 1)
    with pytest.raises(BadImage) as problem:
        convert_image(source)
    assert str(problem.value) == "The image's dimensions are too large."


def test_the_unreadable_message_is_exact():
    with pytest.raises(BadImage) as problem:
        convert_image(b"not a picture")
    assert str(problem.value) == "The attachment isn't an image the bot can read."


def test_a_png_exactly_at_the_size_limit_stays_a_png_and_one_byte_less_becomes_a_jpeg(monkeypatch):
    source = png(Image.effect_noise((64, 64), 80).convert("RGB"))  # noise: a JPEG is far smaller than the PNG
    size = len(images._encode(images._upright_srgb(Image.open(io.BytesIO(source))), "PNG"))
    monkeypatch.setattr(images, "MAX_IMAGE_BYTES", size)
    assert convert_image(source)[1] == "image/png"
    monkeypatch.setattr(images, "MAX_IMAGE_BYTES", size - 1)
    assert convert_image(source)[1] == "image/jpeg"


def test_a_jpeg_exactly_at_the_size_limit_is_kept_as_it_is(monkeypatch):
    noise = Image.effect_noise((64, 64), 80).convert("RGB")
    buffer = io.BytesIO()
    noise.save(buffer, "JPEG")
    source = buffer.getvalue()
    expected = images._encode(
        images._flatten(images._upright_srgb(Image.open(io.BytesIO(source)))), "JPEG", quality=90
    )
    monkeypatch.setattr(images, "MAX_IMAGE_BYTES", len(expected))
    assert convert_image(source) == (expected, "image/jpeg")
    assert expected != images._encode(
        noise, "JPEG", quality=91
    )  # so the quality really is part of this check


def test_encoding_passes_its_options_on():
    noise = Image.effect_noise((64, 64), 80).convert("RGB")
    assert len(images._encode(noise, "JPEG", quality=10)) < len(images._encode(noise, "JPEG", quality=95))


def test_too_big_pictures_shrink_by_three_quarters_each_time_in_both_directions(monkeypatch):
    sizes = []
    real_resize = Image.Image.resize

    def spy(self, size, *args, **kwargs):
        sizes.append(size)
        return real_resize(self, size, *args, **kwargs)

    monkeypatch.setattr(Image.Image, "resize", spy)
    monkeypatch.setattr(images, "MAX_IMAGE_BYTES", 8_000)
    noise = Image.effect_noise((400, 200), 80).convert("RGB")
    data, content_type = convert_image(png(noise))
    assert content_type == "image/jpeg" and len(data) <= 8_000
    assert sizes[0] == (300, 150)
    assert sizes[1] == (225, 112)
