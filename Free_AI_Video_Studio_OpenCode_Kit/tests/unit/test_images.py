from __future__ import annotations

import io

import pytest
from PIL import Image

from free_video_studio.domain.errors import StudioError
from free_video_studio.infrastructure.media.images import (
    fit_contain,
    fit_cover,
    normalize_image_bytes,
)


def _png(size=(64, 48), mode="RGB", color=(10, 120, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, format="PNG")
    return buf.getvalue()


def test_valid_png_normalized_to_rgb() -> None:
    result = normalize_image_bytes(_png())
    assert result.width == 64
    assert result.height == 48
    img = Image.open(io.BytesIO(result.data))
    assert img.format == "PNG"
    assert img.mode == "RGB"


def test_valid_jpg_and_webp() -> None:
    for fmt in ("JPEG", "WEBP"):
        buf = io.BytesIO()
        Image.new("RGB", (32, 20), (200, 10, 10)).save(buf, format=fmt)
        result = normalize_image_bytes(buf.getvalue())
        assert (result.width, result.height) == (32, 20)


def test_corrupt_and_empty_rejected() -> None:
    with pytest.raises(StudioError):
        normalize_image_bytes(b"")
    with pytest.raises(StudioError):
        normalize_image_bytes(b"not an image at all")


def test_oversized_pixels_rejected() -> None:
    with pytest.raises(StudioError):
        normalize_image_bytes(_png(size=(500, 500)), max_pixels=1000)


def test_oversized_bytes_rejected() -> None:
    with pytest.raises(StudioError):
        normalize_image_bytes(_png(), max_mib=0)


def test_animated_webp_rejected() -> None:
    frames = [Image.new("RGB", (10, 10), (i * 20, 0, 0)) for i in range(3)]
    buf = io.BytesIO()
    frames[0].save(buf, format="WEBP", save_all=True, append_images=frames[1:])
    with pytest.raises(StudioError):
        normalize_image_bytes(buf.getvalue())


def test_exif_rotation_applied() -> None:
    img = Image.new("RGB", (40, 20), (1, 2, 3))
    exif = img.getexif()
    exif[274] = 6  # rotate 90
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    result = normalize_image_bytes(buf.getvalue())
    assert (result.width, result.height) == (20, 40)


def test_transparency_flattened() -> None:
    buf = io.BytesIO()
    Image.new("RGBA", (10, 10), (255, 0, 0, 0)).save(buf, format="PNG")
    result = normalize_image_bytes(buf.getvalue())
    img = Image.open(io.BytesIO(result.data))
    assert img.mode == "RGB"


def test_fit_helpers_never_distort() -> None:
    x, y, w, h = fit_contain(100, 50, 200, 200)
    assert (w, h) == (200, 100)
    assert x == 0 and y == 50
    cx, cy, cw, ch = fit_cover(100, 50, 200, 200)
    assert (cw, ch) == (50, 50)
